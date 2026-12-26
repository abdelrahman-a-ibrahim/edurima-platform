"""Becoming an instructor (#476): apply and be answered, or be invited and accept."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.core.queue.models import Job
from edurima.core.queue.registry import JobContext
from edurima.main import create_app
from edurima.modules.admin.models import AuditEntry
from edurima.modules.auth.models import User
from edurima.modules.auth.tokens import issue_access_token
from edurima.modules.instructors import joining
from edurima.modules.instructors.models import InstructorApplication, InstructorInvitation
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from edurima.modules.reports import team
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, app_settings  # noqa: F401

pytestmark = requires_db

MINE = "/me/instructor-application"
INVITED = "/me/instructor-invitation"
APPLICATIONS = "/admin/instructor-applications"
INVITATIONS = "/admin/instructor-invitations"
WORDS = {
    "topic": "Kubernetes for beginners",
    "about": "Eight years of running clusters, and two of teaching.",
    "link": "https://github.com/mona",
}


class Desk:
    """An admin, and as many people as a test needs, on one app."""

    def __init__(self, client: TestClient, settings: Settings) -> None:
        self.client, self.settings = client, settings
        self.admin = _admin_headers(settings)

    def person(self, **fields: Any) -> "Person":
        """A new account: a student with a confirmed address, unless told otherwise."""
        return Person(self, **fields)

    def ask(self, method: str, path: str, **body: Any) -> Any:
        """A request of the admin."""
        return self.client.request(method, path, headers=self.admin, json=body or None)

    def waiting(self) -> set[str]:
        """Accounts whose application an admin sees as waiting."""
        rows = self.ask("GET", APPLICATIONS).json()
        return {r["user_id"] for r in rows if r["status"] == "waiting"}


class Person:
    """One account and its requests."""

    def __init__(self, desk: Desk, **fields: Any) -> None:
        self.desk, self.id = desk, uuid4()
        self.email = f"{uuid4().hex}@example.com"
        values = {
            "email": self.email,
            "email_verified_at": datetime.now(UTC),
            "full_name": "Mona Adel",
            "role": "student",
            "locale": "en",
        } | fields

        async def add(s: Any) -> None:
            s.add(User(id=self.id, tenant_id=DEFAULT_TENANT_ID, **values))

        _db(add)

    def ask(self, method: str, path: str, **body: Any) -> Any:
        """A request of this account."""
        token = issue_access_token(
            self.desk.settings,
            user_id=self.id,
            tenant_id=DEFAULT_TENANT_ID,
            role="student",
            session_id=uuid4(),
            mfa=False,
        )
        return self.desk.client.request(
            method, path, headers={"Authorization": f"Bearer {token}"}, json=body or None
        )

    def role(self) -> str:
        """The role in the database."""
        return _db(lambda s: s.scalar(select(User.role).where(User.id == self.id)))  # type: ignore[no-any-return]

    def emails(self, kind: str) -> list[dict[str, Any]]:
        """Payloads of queued emails of one kind to this address."""
        query = select(Job.payload).where(
            Job.kind == f"notifications.{kind}", Job.payload["email"].astext == self.email
        )

        async def read(s: Any) -> list[dict[str, Any]]:
            return list(await s.scalars(query))

        return _db(read)  # type: ignore[no-any-return]


@pytest.fixture
def desk(app_settings: Settings) -> Iterator[Desk]:  # noqa: F811
    with TestClient(create_app(app_settings)) as client:
        yield Desk(client, app_settings)


def _audited(target_id: str | UUID) -> list[tuple[str, Any, Any]]:
    """What the audit log says about one target, oldest first."""

    async def read(s: Any) -> list[tuple[str, Any, Any]]:
        rows = await s.scalars(
            select(AuditEntry)
            .where(AuditEntry.target_id == UUID(str(target_id)))
            .order_by(AuditEntry.id)
        )
        return [(r.action, r.before, r.after) for r in rows]

    return _db(read)  # type: ignore[no-any-return]


# --- Applying -----------------------------------------------------------------------------
def test_an_application_is_approved(desk: Desk) -> None:
    mona = desk.person()
    assert mona.ask("GET", MINE).json() == {
        "application": None,
        "invitation": None,
        "blocked": None,
    }
    sent = mona.ask("POST", MINE, **WORDS)
    assert sent.status_code == 201
    application = sent.json()["id"]
    # One at a time; and the admin sees whose it is.
    assert mona.ask("POST", MINE, **WORDS).json()["reason"] == "application_waiting"
    [row] = [r for r in desk.ask("GET", APPLICATIONS).json() if r["id"] == application]
    assert (row["full_name"], row["email"], row["topic"]) == (
        "Mona Adel",
        mona.email,
        WORDS["topic"],
    )
    assert _db(team.waiting)["applications"] >= 1

    assert desk.ask("POST", f"{APPLICATIONS}/{application}/approve").status_code == 204
    assert mona.role() == "instructor"
    [email] = mona.emails("send_instructor_welcome")
    assert email["applied"] is True
    assert email["link"].endswith("/en/login?next=/en/teaching/profile")
    # Decided once.
    for action, body in (("approve", {}), ("reject", {"reason": "Too late."})):
        again = desk.ask("POST", f"{APPLICATIONS}/{application}/{action}", **body)
        assert again.json()["reason"] == "application_decided"
    assert _audited(application) == [
        ("instructor_application.approve", {"status": "waiting"}, {"status": "approved"})
    ]
    assert _audited(mona.id) == [("user.role", {"role": "student"}, {"role": "instructor"})]


def test_a_refused_person_gets_the_reason_and_may_apply_again(desk: Desk) -> None:
    omar = desk.person(locale="ar")
    first = omar.ask("POST", MINE, topic="Kafka", about="I used it at work for years.").json()["id"]
    # Nobody is refused without a word.
    for body in ({}, {"reason": "  "}):
        assert desk.ask("POST", f"{APPLICATIONS}/{first}/reject", **body).status_code == 422
    reason = "We need a short video of you teaching."
    assert desk.ask("POST", f"{APPLICATIONS}/{first}/reject", reason=reason).status_code == 204

    assert omar.role() == "student"
    answer = omar.ask("GET", MINE).json()["application"]
    assert (answer["status"], answer["reason"]) == ("rejected", reason)
    [email] = omar.emails("send_instructor_refused")
    assert email["reason"] == reason
    assert email["link"].endswith("/ar/teach-with-us")
    # The log outlives the account, so it has no words of anybody.
    assert _audited(first) == [
        ("instructor_application.reject", {"status": "waiting"}, {"status": "rejected"})
    ]

    second = omar.ask("POST", MINE, **WORDS).json()
    assert second["id"] != first
    assert (second["status"], second["reason"]) == ("waiting", "")
    # The admin's old page can't decide about the new words.
    assert desk.ask("POST", f"{APPLICATIONS}/{first}/approve").status_code == 404


def test_an_application_can_be_taken_back_while_it_waits(desk: Desk) -> None:
    mona = desk.person()
    application = mona.ask("POST", MINE, **WORDS).json()["id"]
    assert str(mona.id) in desk.waiting()
    assert mona.ask("DELETE", MINE).status_code == 204
    assert mona.ask("GET", MINE).json()["application"] is None
    assert desk.ask("POST", f"{APPLICATIONS}/{application}/approve").status_code == 404
    assert mona.role() == "student"


def test_who_cannot_apply(desk: Desk) -> None:
    parent = desk.person()
    child = desk.person(
        guardian_id=parent.id, email=None, email_verified_at=None, username=f"u{uuid4().hex[:10]}"
    )
    staff = desk.person(role="instructor")
    for who, reason in (
        (parent, "has_children"),
        (child, "not_own_account"),
        (staff, "already_staff"),
    ):
        assert who.ask("GET", MINE).json()["blocked"] == reason
        refused = who.ask("POST", MINE, **WORDS)
        assert (refused.status_code, refused.json()["reason"]) == (409, reason)


@pytest.mark.parametrize(
    "wrong",
    [
        {"topic": " "},
        {"about": "Hi"},
        {"link": "http://example.com/me"},
        {"link": "javascript:alert(1)"},
        {"link": "https://edurima.com@evil.example/x"},
    ],
)
def test_wrong_words_are_refused(desk: Desk, wrong: dict[str, str]) -> None:
    assert desk.person().ask("POST", MINE, **{**WORDS, **wrong}).status_code == 422


def test_suspended_people_and_new_instructors_do_not_wait(desk: Desk) -> None:
    gone, made = desk.person(), desk.person()
    for who in (gone, made):
        assert who.ask("POST", MINE, **WORDS).status_code == 201
    assert {str(gone.id), str(made.id)} <= desk.waiting()
    _db(lambda s: s.execute(update(User).where(User.id == gone.id).values(is_active=False)))
    # The other way, from the person's page.
    assert desk.ask("PUT", f"/admin/people/{made.id}/role", role="instructor").status_code == 204
    assert not {str(gone.id), str(made.id)} & desk.waiting()


# --- Invitations --------------------------------------------------------------------------
def test_an_invited_person_accepts(desk: Desk) -> None:
    mona = desk.person()
    # Typed with other letters: still the same address.
    invited = desk.ask("POST", INVITATIONS, email=mona.email.upper(), locale="ar")
    assert invited.status_code == 201
    invitation = invited.json()["id"]
    [email] = mona.emails("send_instructor_invitation")
    assert email["link"].endswith("/ar/teach-with-us")
    assert mona.ask("GET", MINE).json()["invitation"]["id"] == invitation
    # An application of theirs that waits is settled with it.
    assert mona.ask("POST", MINE, **WORDS).status_code == 201

    assert mona.ask("POST", f"{INVITED}/accept").status_code == 204
    assert mona.role() == "instructor"
    [email] = mona.emails("send_instructor_welcome")
    assert email["applied"] is False
    state = mona.ask("GET", MINE).json()
    assert (state["invitation"], state["application"]["status"]) == (None, "approved")
    [row] = [r for r in desk.ask("GET", INVITATIONS).json() if r["id"] == invitation]
    assert row["accepted_at"] is not None
    assert row["user_id"] == str(mona.id)
    # Used up, for them and for the admin.
    assert mona.ask("POST", f"{INVITED}/accept").status_code == 404
    assert desk.ask("DELETE", f"{INVITATIONS}/{invitation}").status_code == 204
    assert [action for action, *_ in _audited(invitation)] == ["instructor_invitation.send"]


def test_nobody_else_can_use_an_invitation(desk: Desk) -> None:
    mona, other = desk.person(), desk.person()
    # Somebody typed Mona's address but never proved that it is theirs.
    unproven = desk.person(email_verified_at=None)
    for who in (mona, unproven):
        assert desk.ask("POST", INVITATIONS, email=who.email, locale="en").status_code == 201
    for who in (other, unproven):
        assert who.ask("GET", MINE).json()["invitation"] is None
        assert who.ask("POST", f"{INVITED}/accept").status_code == 404
        assert who.role() == "student"
    # Declining is only about one's own.
    assert other.ask("DELETE", INVITED).status_code == 204
    assert mona.ask("GET", MINE).json()["invitation"] is not None


def test_an_invitation_ends(desk: Desk) -> None:
    cancelled, declined, expired = desk.person(), desk.person(), desk.person()
    ids = {
        who.email: desk.ask("POST", INVITATIONS, email=who.email, locale="en").json()["id"]
        for who in (cancelled, declined, expired)
    }
    assert desk.ask("DELETE", f"{INVITATIONS}/{ids[cancelled.email]}").status_code == 204
    # An email that is still in the queue isn't sent.
    assert cancelled.emails("send_instructor_invitation") == []
    assert declined.ask("DELETE", INVITED).status_code == 204
    past = datetime.now(UTC) - timedelta(minutes=1)
    _db(
        lambda s: s.execute(
            update(InstructorInvitation)
            .where(InstructorInvitation.email == expired.email)
            .values(expires_at=past)
        )
    )
    for who in (cancelled, declined, expired):
        assert who.ask("POST", f"{INVITED}/accept").status_code == 404
        assert who.role() == "student"
    left = {r["id"] for r in desk.ask("GET", INVITATIONS).json()}
    assert not left & set(ids.values())
    assert [action for action, *_ in _audited(ids[cancelled.email])] == [
        "instructor_invitation.send",
        "instructor_invitation.cancel",
    ]


def test_sending_again_keeps_one_invitation(desk: Desk) -> None:
    mona = desk.person()
    first = desk.ask("POST", INVITATIONS, email=mona.email, locale="ar").json()
    second = desk.ask("POST", INVITATIONS, email=mona.email, locale="en").json()
    assert first["id"] == second["id"]
    assert second["locale"] == "en"
    assert second["expires_at"] > first["expires_at"]
    # The first email had not left yet: only the new one goes out.
    [email] = mona.emails("send_instructor_invitation")
    assert email["locale"] == "en"


def test_who_cannot_be_invited(desk: Desk) -> None:
    parent, staff = desk.person(), desk.person(role="instructor")
    desk.person(guardian_id=parent.id)
    for who, reason in ((parent, "has_children"), (staff, "already_staff")):
        refused = desk.ask("POST", INVITATIONS, email=who.email, locale="en")
        assert (refused.status_code, refused.json()["reason"]) == (409, reason)
    assert desk.ask("POST", INVITATIONS, email="mona", locale="en").status_code == 422


def test_a_parent_cannot_accept(desk: Desk) -> None:
    mona = desk.person()
    desk.ask("POST", INVITATIONS, email=mona.email, locale="en")
    desk.person(guardian_id=mona.id)
    refused = mona.ask("POST", f"{INVITED}/accept")
    assert (refused.status_code, refused.json()["reason"]) == (409, "has_children")
    # Nothing changed: the invitation still waits.
    assert mona.role() == "student"
    assert mona.ask("GET", MINE).json()["invitation"] is not None


# --- Access, emails, and personal data ------------------------------------------------------
def test_only_admins_decide_and_invite(desk: Desk) -> None:
    mona = desk.person()
    application = mona.ask("POST", MINE, **WORDS).json()["id"]
    for method, path, body in (
        ("GET", APPLICATIONS, {}),
        ("POST", f"{APPLICATIONS}/{application}/approve", {}),
        ("POST", f"{APPLICATIONS}/{application}/reject", {"reason": "No."}),
        ("GET", INVITATIONS, {}),
        ("POST", INVITATIONS, {"email": mona.email, "locale": "en"}),
        ("DELETE", f"{INVITATIONS}/{uuid4()}", {}),
    ):
        assert mona.ask(method, path, **body).status_code == 403
        assert desk.client.request(method, path, json=body or None).status_code == 401
    assert desk.client.get(MINE).status_code == 401
    assert mona.role() == "student"


def test_the_emails_say_what_happened(monkeypatch: pytest.MonkeyPatch) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    ctx: Any = JobContext.__new__(JobContext)
    base = {"email": "m@example.com", "name": "Mona", "locale": "en", "link": "https://x/y"}
    until = datetime(2027, 1, 24, 12, tzinfo=UTC).isoformat()

    async def send() -> None:
        await handlers.send_instructor_invitation(ctx, {**base, "expires_at": until})
        await handlers.send_instructor_welcome(ctx, {**base, "applied": True})
        await handlers.send_instructor_refused(
            ctx, {**base, "reason": "Add a <b>video</b>.\nThen write again."}
        )

    asyncio.run(send())
    invitation, welcome, refused = mailer.sent
    assert "24 Jan 2027" in invitation.text
    assert "m@example.com" in invitation.text
    assert "Congratulations" in welcome.subject
    assert "two-step" in welcome.text
    assert "Add a <b>video</b>.\nThen write again." in refused.text
    assert "&lt;b&gt;video" in refused.html


def test_personal_data_and_old_rows(desk: Desk) -> None:
    mona, old = desk.person(), desk.person()
    for who in (mona, old):
        application = who.ask("POST", MINE, **WORDS).json()["id"]
        desk.ask("POST", f"{APPLICATIONS}/{application}/reject", reason="Not now.")
        desk.ask("POST", INVITATIONS, email=who.email, locale="en")
    data = _db(lambda s: export_user_data(s, mona.id))
    assert data["instructor_application"][0]["about"] == WORDS["about"]
    assert data["instructor_invitation"][0]["email"] == mona.email

    def rows(who: Person) -> tuple[int, int]:
        async def count(s: Any) -> tuple[int, int]:
            a = select(InstructorApplication).where(InstructorApplication.user_id == who.id)
            i = select(InstructorInvitation).where(InstructorInvitation.email == who.email)
            return len(list(await s.scalars(a))), len(list(await s.scalars(i)))

        return _db(count)  # type: ignore[no-any-return]

    # Half a year later the application goes, and the invitation when it expires.
    async def age(s: Any) -> None:
        long_ago = datetime.now(UTC) - timedelta(days=joining.KEEP_DAYS + 1)
        await s.execute(
            update(InstructorApplication)
            .where(InstructorApplication.user_id == old.id)
            .values(decided_at=long_ago)
        )
        await s.execute(
            update(InstructorInvitation)
            .where(InstructorInvitation.email == old.email)
            .values(expires_at=long_ago)
        )

    _db(age)
    assert _db(joining.purge) >= 2
    assert (rows(old), rows(mona)) == ((0, 0), (1, 1))
    _db(lambda s: erase_user_data(s, mona.id))
    assert rows(mona) == (0, 0)
