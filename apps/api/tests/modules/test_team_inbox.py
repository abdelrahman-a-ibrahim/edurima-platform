"""The team's email address, set from the admin panel (#474)."""

import asyncio
from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from edurima.core.config import Settings
from edurima.core.queue.models import Job
from edurima.core.queue.registry import JobContext
from edurima.core.tenancy import reset_current_tenant, set_current_tenant
from edurima.main import create_app
from edurima.modules.admin.models import AuditEntry
from edurima.modules.notifications import handlers, team
from edurima.modules.notifications.mailer import MemoryMailer
from edurima.modules.notifications.models import TeamInbox
from tests.conftest import requires_db
from tests.modules.test_audit_log import _headers
from tests.modules.test_billing import _db, app_settings, student

__all__ = ["app_settings", "student"]
pytestmark = requires_db

PATH = "/admin/team-inbox"


@pytest.fixture
def admin(app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    """An admin, and no inbox before or after."""

    async def clear(session: Any) -> None:
        await session.execute(delete(TeamInbox))

    _db(clear)
    with TestClient(create_app(app_settings), headers=_headers(app_settings, uuid4())) as client:
        yield client
    _db(clear)


def _address() -> str:
    return f"team-{uuid4().hex[:10]}@example.com"


def _audited(target_id: UUID) -> list[tuple[str, Any, Any]]:
    """What the audit log says about this inbox, oldest first."""

    async def read(session: Any) -> list[tuple[str, Any, Any]]:
        rows = await session.scalars(
            select(AuditEntry).where(AuditEntry.target_id == target_id).order_by(AuditEntry.id)
        )
        return [(r.action, r.before, r.after) for r in rows]

    return _db(read)  # type: ignore[no-any-return]


def _first_emails(email: str) -> int:
    """How many first emails are queued for this address."""
    query = select(Job.id).where(
        Job.kind == "notifications.send_team_inbox_set", Job.payload["email"].astext == email
    )

    async def read(session: Any) -> int:
        return len(list(await session.scalars(query)))

    return _db(read)  # type: ignore[no-any-return]


def test_an_admin_sets_changes_and_removes_it(admin: TestClient) -> None:
    assert admin.get(PATH).json() == {"email": None, "locale": "ar"}
    first, second = _address(), _address()
    assert admin.put(PATH, json={"email": first.upper(), "locale": "ar"}).status_code == 200
    assert admin.get(PATH).json() == {"email": first, "locale": "ar"}
    row = _db(team.get_inbox).id

    # Another one replaces it: one inbox, and the new address gets the first email.
    assert admin.put(PATH, json={"email": second, "locale": "en"}).status_code == 200
    assert admin.get(PATH).json() == {"email": second, "locale": "en"}
    assert (_first_emails(first), _first_emails(second)) == (1, 1)
    # The same again only sends the email again.
    assert admin.put(PATH, json={"email": second, "locale": "en"}).status_code == 200
    assert _first_emails(second) == 2

    assert admin.delete(PATH).status_code == 204
    assert admin.get(PATH).json()["email"] is None
    # Nothing left to remove: fine, and nothing to log.
    assert admin.delete(PATH).status_code == 204
    old, new = {"email": first, "locale": "ar"}, {"email": second, "locale": "en"}
    assert _audited(row) == [
        ("team_inbox.set", {}, old),
        ("team_inbox.set", old, new),
        ("team_inbox.remove", new, {}),
    ]


@pytest.mark.parametrize(
    "body", [{"email": "team", "locale": "ar"}, {"email": "a@example.com", "locale": "fr"}, {}]
)
def test_a_wrong_address_or_language_is_refused(admin: TestClient, body: dict[str, str]) -> None:
    assert admin.put(PATH, json=body).status_code == 422
    assert admin.get(PATH).json()["email"] is None


def test_only_admins_see_or_change_it(admin: TestClient, student: TestClient) -> None:  # noqa: F811
    body = {"email": _address(), "locale": "en"}
    for who, status in ((student, 403), (TestClient(admin.app), 401)):
        assert who.get(PATH).status_code == status
        assert who.put(PATH, json=body).status_code == status
        assert who.delete(PATH).status_code == status


def test_the_next_email_goes_to_the_new_address(
    admin: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)

    def digest() -> None:
        async def send(session: Any) -> None:
            ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=session)
            await handlers.send_team_digest(ctx, {"counts": {"payments": 1}})

        _db(send)

    digest()
    assert mailer.sent == []
    for locale in ("en", "ar"):
        email = _address()
        admin.put(PATH, json={"email": email, "locale": locale})
        digest()
        assert mailer.sent[-1].to == email and f"/{locale}/admin" in mailer.sent[-1].text


def test_another_academy_has_its_own(admin: TestClient) -> None:
    admin.put(PATH, json={"email": _address(), "locale": "en"})

    async def of_another(session: Any) -> TeamInbox | None:
        token = set_current_tenant(uuid4())
        try:
            return await team.get_inbox(session)
        finally:
            reset_current_tenant(token)

    assert _db(of_another) is None


def test_the_first_email_says_what_will_come(monkeypatch: pytest.MonkeyPatch) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]
    asyncio.run(handlers.send_team_inbox_set(ctx, {"email": "team@example.com", "locale": "en"}))
    [message] = mailer.sent
    assert message.to == "team@example.com" and "/en/admin/settings" in message.text
    assert "Payments that wait" in message.text
