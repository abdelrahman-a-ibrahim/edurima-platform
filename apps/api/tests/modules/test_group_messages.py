"""Messages to the students of a group (#433): who sends, who reads, who gets the email."""

import asyncio
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.queue.models import Job
from edurima.core.queue.registry import JobContext
from edurima.modules.admin.models import AuditEntry
from edurima.modules.auth.models import User
from edurima.modules.cohorts.models import Cohort
from edurima.modules.learning.models import Enrollment
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, _student, app_settings  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_family import _add as _add_child
from tests.modules.test_live_sessions import _assign, _enroll, _make_instructor
from tests.modules.test_waitlist import make_student  # noqa: F401

pytestmark = requires_db

TEXT = {"title": "Before Sunday", "body": "Install Docker.\n\n<b>See you</b>"}


@pytest.fixture
def cohort_id() -> UUID:
    """A new group."""
    return asyncio.run(_make_cohort())[1]


@pytest.fixture
def teacher(app_settings: Settings, cohort_id: UUID) -> tuple[TestClient, dict[str, str]]:  # noqa: F811
    """The group's instructor: a client and its headers."""
    client = _student(app_settings)
    user_id, headers = _make_instructor(app_settings, client)
    _assign(cohort_id, user_id)
    return client, headers


def _send(who: tuple[TestClient, dict[str, str]], cohort: UUID, key: UUID, **text: str) -> Any:
    """Send a message under this id."""
    client, headers = who
    path = f"/cohorts/{cohort}/messages/{key}"
    return client.put(path, json={**TEXT, **text}, headers=headers)


def _emails(cohort_id: UUID, key: UUID) -> dict[str, dict[str, Any]]:
    """The emails of one message: payload by address."""
    rows = _db(
        lambda s: s.scalars(
            select(Job).where(Job.dedupe_key.startswith(f"message:{key}:")).order_by(Job.id)
        )
    )
    return {row.payload["email"]: row.payload for row in rows}


def test_one_email_per_student_and_a_place_on_the_card(
    app_settings: Settings,  # noqa: F811
    cohort_id: UUID,
    teacher: tuple[TestClient, dict[str, str]],
) -> None:
    student, key = _student(app_settings), uuid4()
    _enroll(student, cohort_id)
    # A double click is one message and one email.
    for _ in range(2):
        r = _send(teacher, cohort_id, key)
        assert r.status_code == 200, r.text
        [message] = r.json()
    me = student.get("/me").json()
    [(address, payload)] = _emails(cohort_id, key).items()
    assert address == me["email"] and payload["body"] == TEXT["body"]
    # The student reads it on the group's card; so does somebody who joins later.
    assert student.get("/me/cohorts").json()[0]["messages"] == [message]
    late = _student(app_settings)
    _enroll(late, cohort_id)
    assert late.get(f"/cohorts/{cohort_id}/messages").json() == [message]
    assert len(_emails(cohort_id, key)) == 1

    # Reading only.
    path = f"/cohorts/{cohort_id}/messages/{key}"
    assert student.put(f"{path[:-1]}0", json=TEXT).status_code == 403
    assert student.delete(path).status_code == 403
    client, headers = teacher
    assert client.delete(path, headers=headers).json() == []
    assert client.delete(path, headers=headers).status_code == 404
    # The browser that repeats an old request brings nothing back.
    assert _send(teacher, cohort_id, key).json() == []

    async def actions(s: Any) -> list[str]:
        rows = await s.scalars(
            select(AuditEntry.action)
            .where(AuditEntry.target_id == str(cohort_id))
            .order_by(AuditEntry.id)
        )
        return list(rows)

    assert _db(actions)[-2:] == ["cohort.message", "cohort.message_delete"]


def test_strangers_and_other_instructors_get_404(
    app_settings: Settings,  # noqa: F811
    cohort_id: UUID,
    teacher: tuple[TestClient, dict[str, str]],
) -> None:
    key = uuid4()
    _send(teacher, cohort_id, key)
    other = _student(app_settings)
    assert other.get(f"/cohorts/{cohort_id}/messages").status_code == 404
    _, headers = _make_instructor(app_settings, other)
    assert _send((other, headers), cohort_id, uuid4()).status_code == 404
    path = f"/cohorts/{cohort_id}/messages/{key}"
    assert other.delete(path, headers=headers).status_code == 404
    # A message of one group isn't reachable through another one.
    second = asyncio.run(_make_cohort())[1]
    admin = (other, _admin_headers(app_settings))
    assert _send(admin, second, key).status_code == 404
    assert _send(admin, uuid4(), uuid4()).status_code == 404


def test_the_limit_and_closed_groups(
    cohort_id: UUID, teacher: tuple[TestClient, dict[str, str]]
) -> None:
    client, headers = teacher
    keys = [uuid4() for _ in range(4)]
    for key in keys[:3]:
        assert _send(teacher, cohort_id, key).status_code == 200
    # Deleting one makes no room.
    client.delete(f"/cohorts/{cohort_id}/messages/{keys[0]}", headers=headers)
    r = _send(teacher, cohort_id, keys[3])
    assert (r.status_code, r.json()["reason"]) == (409, "messages_today")

    draft = asyncio.run(_make_cohort())[1]
    _assign(draft, UUID(client.get("/me").json()["id"]))
    _db(lambda s: s.execute(update(Cohort).where(Cohort.id == draft).values(status="draft")))
    assert _send(teacher, draft, uuid4()).json()["reason"] == "group_closed"


@pytest.mark.parametrize(
    "text", [{"title": "a\nBcc: x@x.com"}, {"title": "  "}, {"body": " \n "}, {"body": "a\x00b"}]
)
def test_refused_texts(
    cohort_id: UUID, teacher: tuple[TestClient, dict[str, str]], text: dict[str, str]
) -> None:
    assert _send(teacher, cohort_id, uuid4(), **text).status_code == 422


def test_guardians_and_school_accounts(
    cohort_id: UUID,
    teacher: tuple[TestClient, dict[str, str]],
    app_settings: Settings,  # noqa: F811
    make_student: Any,  # noqa: F811
) -> None:
    guardian = make_student()
    child = UUID(_add_child(guardian, full_name="Omar Adel")["id"])
    pupil = _enroll(_student(app_settings), cohort_id)
    _db(
        lambda s: s.execute(
            update(User)
            .where(User.id == pupil)
            .values(email=None, username=f"s{pupil.hex[:12]}", school_account=True)
        )
    )

    async def enroll(s: Any) -> None:
        """The child's place."""
        s.add(Enrollment(tenant_id=DEFAULT_TENANT_ID, user_id=child, cohort_id=cohort_id))

    _db(enroll)
    key = uuid4()
    _send(teacher, cohort_id, key)
    [(address, payload)] = _emails(cohort_id, key).items()
    assert (address, payload["student"]) == (guardian.email, "Omar Adel")


async def test_the_email_is_plain_text(monkeypatch: pytest.MonkeyPatch) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]
    payload = {
        **TEXT,
        "email": "a@x.com",
        "name": "Mona",
        "author": "Ahmed",
        "course_title": "Kubernetes",
        "cohort_name": "24 January 2027 group",
        "link": "https://x",
    }
    await handlers.send_group_message(ctx, {**payload, "locale": "ar", "student": ""})
    await handlers.send_group_message(ctx, {**payload, "locale": "en", "student": "Omar"})
    ar, en = mailer.sent
    assert ar.subject == "Kubernetes: Before Sunday" and "رسالة من Ahmed إلى مجموعتك" in ar.text
    # Tags show as typed; every line stays a line, in the direction of its own language.
    lines = ("Install Docker.", "\u00a0", "&lt;b&gt;See you&lt;/b&gt;")
    assert "".join(f'<div dir="auto">{line}</div>' for line in lines) in ar.html
    assert "the group of Omar" in en.text and TEXT["body"] in en.text
