"""Consulting and team-training requests (#32): the public form and the admin list."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from edurima.core.config import Settings
from edurima.core.queue.models import OutboxEvent
from edurima.core.queue.registry import JobContext
from edurima.main import create_app
from edurima.modules.leads import service
from edurima.modules.leads.models import Lead
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from edurima.modules.notifications.models import TeamInbox
from tests.conftest import requires_db
from tests.modules.test_auth import _ensure_default_tenant
from tests.modules.test_billing import _admin_headers, _db, app_settings, student  # noqa: F401

pytestmark = requires_db


@pytest.fixture(autouse=True)
def _tenant() -> None:
    """The form works without an account, so nothing else creates the tenant."""
    asyncio.run(_ensure_default_tenant())


def _form(**changes: Any) -> dict[str, Any]:
    """A good request with its own email address."""
    return {
        "kind": "team_training",
        "name": "Mona Ali",
        "email": f"mona-{uuid4().hex[:10]}@company.com",
        "company": "Company",
        "team_size": 12,
        "message": "We need Kubernetes training.\nIn March.",
        "locale": "en",
        **changes,
    }


def _count(email: str) -> int:
    """Requests stored for ``email``."""
    return _db(lambda s: s.scalar(select(func.count(Lead.id)).where(Lead.email == email)))


def test_a_request_is_stored_and_announced(app_settings: Settings) -> None:  # noqa: F811
    form = _form(phone="  ", name="Mona\r\nBcc: x@evil.example")
    with TestClient(create_app(app_settings)) as client:
        response = client.post("/leads", json=form)
        assert (response.status_code, response.json()) == (202, {"status": "received"})
        listed = client.get("/admin/leads", headers=_admin_headers(app_settings)).json()
    lead = next(row for row in listed if row["email"] == form["email"])
    # Line breaks are gone from the name (it goes into a subject); a blank phone is none.
    assert (lead["name"], lead["phone"], lead["status"]) == (
        "Mona Bcc: x@evil.example",
        None,
        "new",
    )
    assert lead["message"] == form["message"]
    # The team's email is queued in the same transaction.
    assert _db(
        lambda s: s.scalar(
            select(func.count(OutboxEvent.id)).where(
                OutboxEvent.topic == "leads.received",
                OutboxEvent.payload["lead_id"].astext == lead["id"],
            )
        )
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"message": "short"},
        {"email": "not-an-email"},
        {"kind": "anything"},
        {"phone": "call me"},
        {"team_size": 0},
        {"message": "x" * 4001},
        {"org_type": "kindergarten"},
        {"students": 0},
        {"grades": "x" * 121},
        {"name": "   "},
    ],
)
def test_bad_forms_are_refused(app_settings: Settings, changes: dict[str, Any]) -> None:  # noqa: F811
    with TestClient(create_app(app_settings)) as client:
        assert client.post("/leads", json=_form(**changes)).status_code == 422


def test_a_school_says_who_will_learn(app_settings: Settings) -> None:  # noqa: F811
    school = {"org_type": "school", "students": 240, "grades": "Grades 7 to 9", "team_size": None}
    form = _form(kind="curriculum", company="Nile School", **school)
    with TestClient(create_app(app_settings)) as client:
        assert client.post("/leads", json=form).status_code == 202
        listed = client.get("/admin/leads", headers=_admin_headers(app_settings)).json()
    lead = next(row for row in listed if row["email"] == form["email"])
    assert {k: lead[k] for k in school} == school
    assert lead["kind"] == "curriculum"


def test_a_bot_gets_the_same_answer_but_nothing_is_stored(app_settings: Settings) -> None:  # noqa: F811
    form = _form(website="https://spam.example")
    with TestClient(create_app(app_settings)) as client:
        assert client.post("/leads", json=form).json() == {"status": "received"}
    assert _count(form["email"]) == 0


def test_one_address_cannot_flood_the_form(app_settings: Settings) -> None:  # noqa: F811
    with TestClient(create_app(app_settings)) as client:
        codes = [client.post("/leads", json=_form()).status_code for _ in range(6)]
    assert codes == [202] * 5 + [429]


def test_admins_move_a_request_and_it_is_audited(app_settings: Settings) -> None:  # noqa: F811
    form = _form()
    headers = _admin_headers(app_settings)
    with TestClient(create_app(app_settings)) as client:
        client.post("/leads", json=form)
        rows = client.get("/admin/leads", headers=headers).json()
        lead_id = next(r["id"] for r in rows if r["email"] == form["email"])
        url = f"/admin/leads/{lead_id}"
        assert client.patch(url, json={"status": "contacted"}, headers=headers).status_code == 200
        # The same status again changes nothing and is not logged twice.
        client.patch(url, json={"status": "contacted"}, headers=headers)
        moved = client.get("/admin/leads?status=contacted", headers=headers).json()
        assert lead_id in {r["id"] for r in moved}
        log = client.get(
            f"/admin/audit-log?target_type=lead&target_id={lead_id}", headers=headers
        ).json()
        assert [(e["before"], e["after"]) for e in log] == [
            ({"status": "new"}, {"status": "contacted"})
        ]
        missing = client.patch(
            f"/admin/leads/{uuid4()}", json={"status": "closed"}, headers=headers
        )
        assert missing.status_code == 404


def test_a_question_from_the_help_page(app_settings: Settings) -> None:  # noqa: F811
    """Stored like a request, and the admin can look at each kind alone (#446)."""
    asked = _form(kind="question", company=None, team_size=None)
    offer = _form()
    headers = _admin_headers(app_settings)
    with TestClient(create_app(app_settings)) as client:
        assert client.post("/leads", json=asked).status_code == 202
        client.post("/leads", json=offer)

        def emails(query: str) -> set[str]:
            rows = client.get(f"/admin/leads?limit=200{query}", headers=headers).json()
            return {r["email"] for r in rows}

        both = {asked["email"], offer["email"]}
        assert both <= emails("")
        assert emails("&source=questions") & both == {asked["email"]}
        assert emails("&source=organisations") & both == {offer["email"]}
        assert client.get("/admin/leads?source=x", headers=headers).status_code == 422


def test_only_admins_read_requests(student: TestClient) -> None:  # noqa: F811
    assert student.get("/admin/leads").status_code == 403
    assert student.patch(f"/admin/leads/{uuid4()}", json={"status": "closed"}).status_code == 403


def test_a_person_can_export_the_requests_they_sent(student: TestClient) -> None:  # noqa: F811
    form = _form(email=student.get("/me").json()["email"].upper())
    student.post("/leads", json=form)
    requests = student.get("/me/export").json()["team_requests"]
    assert [r["message"] for r in requests] == [form["message"]]


def test_old_requests_are_deleted(app_settings: Settings) -> None:  # noqa: F811
    old, recent = _form(), _form()
    with TestClient(create_app(app_settings)) as client:
        client.post("/leads", json=old)
        client.post("/leads", json=recent)
    long_ago = datetime.now(UTC) - timedelta(days=app_settings.retention_leads_days + 1)
    _db(
        lambda s: s.execute(
            update(Lead).where(Lead.email == old["email"]).values(created_at=long_ago)
        )
    )
    _db(lambda s: service.purge_old(s, app_settings))
    assert (_count(old["email"]), _count(recent["email"])) == (0, 1)


def test_the_team_can_reply_to_the_person(monkeypatch: pytest.MonkeyPatch) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    payload = {**_form(name="<b>Mona</b>", phone=None), "lead_locale": "en"}
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]

    def send(team_email: str | None) -> None:
        async def inbox(_: Any) -> TeamInbox | None:
            return TeamInbox(email=team_email, locale="en") if team_email else None

        monkeypatch.setattr(handlers, "get_inbox", inbox)
        asyncio.run(handlers.send_lead_received(ctx, payload))

    # No inbox configured: nothing is sent, and the job does not fail.
    send(None)
    assert mailer.sent == []
    send("team@edurima.example")
    message = mailer.sent[0]
    assert (message.to, message.reply_to) == ("team@edurima.example", payload["email"])
    assert "Team size: 12" in message.text and "Students" not in message.text
    # A school's request names the students and the grades.
    payload |= {
        "kind": "platform_access",
        "org_type": "school",
        "students": 240,
        "grades": "7 to 9",
    }
    send("team@edurima.example")
    school = mailer.sent[1]
    assert "platform access" in school.subject
    for line in ("Type: school", "Students: 240", "Grades or years: 7 to 9"):
        assert line in school.text
    # Text from a stranger is escaped in the HTML.
    assert "<b>Mona</b>" not in message.html and "&lt;b&gt;Mona" in message.html
    # A question from the help page isn't about an organisation (#446).
    payload |= {"kind": "question", "org_type": None, "students": None, "grades": None}
    send("team@edurima.example")
    assert "help page" in mailer.sent[2].text and "organisations" not in mailer.sent[2].text
