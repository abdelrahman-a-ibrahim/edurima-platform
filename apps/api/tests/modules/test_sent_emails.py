"""What became of a person's emails, and sending a failed one again (#488)."""

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.queue import registry
from edurima.core.queue.jobs import enqueue_job
from edurima.core.queue.models import Job
from edurima.core.queue.retention import purge_queue_rows_for
from edurima.handlers import register_all_handlers
from edurima.modules.admin.models import AuditEntry
from edurima.modules.notifications.sent import PREFIX
from edurima.modules.reports import team
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, _student, app_settings

__all__ = ["app_settings"]  # a borrowed fixture

DICTIONARIES = Path(__file__).parents[3] / "web/src/i18n/dictionaries"
# Other tests read every refund email of the shared database and look at its order.
DROPPED = {"redacted": True, "order_id": ""}
SECRET = "https://www.edurima.com/en/reset?token=very-secret"  # noqa: S105 - test value


@pytest.fixture
def person(app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    with _student(app_settings) as client:
        yield client


def _email(kind: str, address: str, status: str, **values: Any) -> UUID:
    """A job that sends an email, in the state it reached."""
    key = uuid4().hex

    async def write(s: Any) -> UUID:
        payload = {"email": address, "link": SECRET, "order_id": ""}
        await enqueue_job(s, PREFIX + kind, payload, tenant_id=DEFAULT_TENANT_ID, dedupe_key=key)
        job = await s.scalar(select(Job).where(Job.dedupe_key == key))
        job.status = status
        for name, value in values.items():
            setattr(job, name, value)
        return job.id  # type: ignore[no-any-return]

    return _db(write)  # type: ignore[no-any-return]


def _job(job_id: UUID) -> Job:
    """The job as it is now."""
    return _db(lambda s: s.get(Job, job_id))  # type: ignore[no-any-return]


@requires_db
def test_the_persons_page_lists_their_emails_without_what_they_say(
    person: TestClient,
    app_settings: Settings,  # noqa: F811
) -> None:
    me = person.get("/me").json()
    # The address in an email job can be written in any case.
    done = _email("payment_receipt", me["email"].upper(), "done", payload=DROPPED)
    dead = _email("refund", me["email"], "dead", last_error=f"Refused: {SECRET}")
    _email("refund", f"{uuid4().hex}@example.com", "dead")
    answer = person.get(f"/admin/people/{me['id']}", headers=_admin_headers(app_settings))
    shown = {x["id"]: x for x in answer.json()["emails"]}
    assert {str(done), str(dead)} <= set(shown)
    assert (shown[str(done)]["kind"], shown[str(done)]["state"]) == ("payment_receipt", "sent")
    assert (shown[str(dead)]["state"], shown[str(dead)]["can_retry"]) == ("failed", True)
    assert "secret" not in answer.text and "Refused" not in answer.text


@requires_db
def test_a_failed_email_goes_out_again_once(
    person: TestClient,
    app_settings: Settings,  # noqa: F811
) -> None:
    admin = _admin_headers(app_settings)
    address = f"{uuid4().hex}@example.com"
    failed = _email("refund", address, "dead", attempts=8, last_error="Refused")
    sent = _email("refund", address, "done")
    old = datetime.now(UTC) - timedelta(hours=1)
    late = _email("password_reset_email", address, "dead", created_at=old)

    listed = {x["id"]: x for x in person.get("/admin/emails/failed", headers=admin).json()}
    assert listed[str(failed)]["recipient"] == address
    # Its link stopped working: the person asks for a new one.
    assert not listed[str(late)]["can_retry"] and str(sent) not in listed

    body = {"ids": [str(failed), str(sent), str(late), str(uuid4())]}
    assert person.post("/admin/emails/retry", json=body, headers=admin).json() == {"count": 1}
    assert person.post("/admin/emails/retry", json=body, headers=admin).json() == {"count": 0}
    job = _job(failed)
    assert (job.status, job.attempts, job.last_error) == ("queued", 0, None)
    assert (_job(sent).status, _job(late).status) == ("done", "dead")
    entry = _db(lambda s: s.scalar(select(AuditEntry).where(AuditEntry.target_id == failed)))
    assert (entry.action, entry.after) == ("email.retry", {"kind": "refund"})

    # Students can't look or send.
    assert person.get("/admin/emails/failed").status_code == 403
    assert person.post("/admin/emails/retry", json=body).status_code == 403


@requires_db
def test_the_morning_email_counts_new_failures_and_deleting_forgets_them() -> None:
    address, user_id = f"{uuid4().hex}@example.com", uuid4()
    before = _db(lambda s: team.waiting(s)).get("failed_emails", 0)
    new = _email("refund", address, "dead")
    long_ago = datetime.now(UTC) - timedelta(days=3)
    old = _email("refund", address, "dead", updated_at=long_ago)
    done = _email("refund", address, "done", payload=DROPPED)
    assert _db(lambda s: team.waiting(s))["failed_emails"] == before + 1
    _db(lambda s: purge_queue_rows_for(s, address, user_id))
    assert [_job(x) for x in (new, old, done)] == [None, None, None]


def test_every_email_has_a_name_in_both_languages() -> None:
    register_all_handlers()
    kinds = {k.removeprefix(PREFIX) for k in registry._handlers if k.startswith(PREFIX)}
    for language in ("en", "ar"):
        texts = json.loads((DICTIONARIES / f"{language}.json").read_text())
        assert set(texts["adminEmails"]["kinds"]) == kinds
