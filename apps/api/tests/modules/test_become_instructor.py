"""Becoming an instructor (#476, #482): apply or be invited, then open the emailed link."""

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
from edurima.modules.auth.passwords import hash_password
from edurima.modules.auth.tokens import issue_access_token
from edurima.modules.instructors import joining
from edurima.modules.instructors.models import InstructorApplication, InstructorInvitation
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from edurima.modules.reports import team
from edurima.modules.terms.models import TermsRecord
from tests.conftest import AGREED, requires_db
from tests.modules.test_billing import _admin_headers, _db, app_settings  # noqa: F401

pytestmark = requires_db

APPLY = "/instructor-applications"
OPEN = "/instructor-invitations/open"
ACCEPT = "/instructor-invitations/accept"
APPLICATIONS = "/admin/instructor-applications"
INVITATIONS = "/admin/instructor-invitations"
PASSWORD = "correct horse battery staple 9"  # noqa: S105 - test value
WORDS = {
    "full_name": "Mona Adel",
    "locale": "en",
    "topic": "Kubernetes for beginners",
    "about": "Eight years of running clusters, and two of teaching.",
    "link": "https://github.com/mona",
}


def _email() -> str:
    return f"{uuid4().hex}@example.com"


class Desk:
    """An admin and visitors on one app."""

    def __init__(self, client: TestClient, settings: Settings) -> None:
        self.client, self.settings = client, settings
        self.admin = _admin_headers(settings)

    def ask(self, method: str, path: str, **body: Any) -> Any:
        """A request of the admin."""
        return self.client.request(method, path, headers=self.admin, json=body or None)

    def visit(self, path: str, **body: Any) -> Any:
        """A form of somebody without an account."""
        return self.client.post(path, json=body)

    def apply(self, email: str, **words: Any) -> str:
        """Apply, and return the application's id."""
        assert self.visit(APPLY, **{**WORDS, "email": email, **words}).status_code == 202
        return next(r["id"] for r in self.applications() if r["email"] == email)

    def applications(self) -> list[dict[str, Any]]:
        """What the admin sees."""
        rows: list[dict[str, Any]] = self.ask("GET", APPLICATIONS).json()
        return rows

    def invite(self, email: str, locale: str = "en") -> Any:
        """The admin invites an address."""
        return self.ask("POST", INVITATIONS, email=email, locale=locale)


def _account(**fields: Any) -> UUID:
    """An account: a student with a confirmed address, unless told otherwise."""
    values = {
        "id": uuid4(),
        "email": _email(),
        "email_verified_at": datetime.now(UTC),
        "full_name": "Mona Adel",
        "password_hash": hash_password(PASSWORD),
        "role": "student",
        "locale": "en",
    } | fields

    async def add(s: Any) -> None:
        s.add(User(tenant_id=DEFAULT_TENANT_ID, **values))

    _db(add)
    return values["id"]  # type: ignore[no-any-return]


def _user(email: str) -> User | None:
    """The account of an address, from the database."""
    return _db(lambda s: s.scalar(select(User).where(User.email == email)))  # type: ignore[no-any-return]


def _emails(kind: str, email: str) -> list[dict[str, Any]]:
    """Payloads of queued emails of one kind to an address."""
    query = select(Job.payload).where(
        Job.kind == f"notifications.{kind}", Job.payload["email"].astext == email
    )

    async def read(s: Any) -> list[dict[str, Any]]:
        return list(await s.scalars(query))

    return _db(read)  # type: ignore[no-any-return]


def _token(kind: str, email: str) -> str:
    """The token in the only queued email of a kind."""
    [sent] = _emails(kind, email)
    return str(sent["link"].split("token=")[1])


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
def test_a_visitor_applies_is_approved_and_teaches(desk: Desk) -> None:
    email = _email()
    application = desk.apply(email)
    [row] = [r for r in desk.applications() if r["id"] == application]
    assert (row["full_name"], row["status"], row["topic"]) == (
        "Mona Adel",
        "waiting",
        WORDS["topic"],
    )
    assert _db(team.waiting)["applications"] >= 1
    # Applying makes no account.
    assert _user(email) is None

    assert desk.ask("POST", f"{APPLICATIONS}/{application}/approve").status_code == 204
    # One email, with the link; the account opens only behind it.
    assert _user(email) is None
    [sent] = _emails("send_instructor_approved", email)
    assert sent["name"] == "Mona Adel"
    assert "/en/instructor-invitation?token=" in sent["link"]
    assert _audited(application) == [
        ("instructor_application.approve", {"status": "waiting"}, {"status": "approved"})
    ]
    # Decided once.
    for action, body in (("approve", {}), ("reject", {"reason": "Too late."})):
        again = desk.ask("POST", f"{APPLICATIONS}/{application}/{action}", **body)
        assert again.json()["reason"] == "application_decided"

    token = _token("send_instructor_approved", email)
    shown = desk.visit(OPEN, token=token).json()
    assert (shown["email"], shown["full_name"], shown["has_account"]) == (
        email,
        "Mona Adel",
        False,
    )
    # A new account needs a name and a good password; a mistake doesn't use the link up.
    assert desk.visit(ACCEPT, token=token).json()["reason"] == "password_needed"
    for weak in ("password", f"{email.split('@')[0]}-1"):
        assert (
            desk.visit(
                ACCEPT, token=token, full_name="Mona", password=weak, terms=AGREED
            ).status_code
            == 422
        )
    # Without the terms there is no account (#486).
    unsure = desk.visit(ACCEPT, token=token, full_name="Mona A.", password=PASSWORD)
    assert unsure.json()["reason"] == "terms_needed"
    done = desk.visit(ACCEPT, token=token, full_name="Mona A.", password=PASSWORD, terms=AGREED)
    assert done.status_code == 204
    recorded = select(TermsRecord).join(User).where(User.email == email)
    agreed = _db(lambda s: s.scalar(recorded))
    assert (agreed.place, agreed.documents) == ("instructor", ["terms", "privacy"])
    user = _user(email)
    assert user is not None
    assert (user.role, user.full_name) == ("instructor", "Mona A.")
    assert user.email_verified_at is not None
    # The link works once.
    for path in (OPEN, ACCEPT):
        assert desk.visit(path, token=token).status_code == 404
    # They log in as an instructor, and set up the second step.
    login = desk.visit("/auth/login", email=email, password=PASSWORD, as_instructor=True)
    assert (login.status_code, login.json()["mfa"]) == (200, "setup")


def test_a_refused_person_gets_the_reason_and_may_apply_again(desk: Desk) -> None:
    email = _email()
    first = desk.apply(email, locale="ar", link=None)
    # Nobody is refused without a word.
    for body in ({}, {"reason": "  "}):
        assert desk.ask("POST", f"{APPLICATIONS}/{first}/reject", **body).status_code == 422
    reason = "We need a short video of you teaching."
    assert desk.ask("POST", f"{APPLICATIONS}/{first}/reject", reason=reason).status_code == 204
    [sent] = _emails("send_instructor_refused", email)
    assert (sent["reason"], sent["locale"], sent["name"]) == (reason, "ar", "Mona Adel")
    # The log has no words of anybody.
    assert _audited(first) == [
        ("instructor_application.reject", {"status": "waiting"}, {"status": "rejected"})
    ]
    assert desk.visit(APPLY, **{**WORDS, "email": email}).status_code == 202
    mine = [r["status"] for r in desk.applications() if r["email"] == email]
    assert mine == ["waiting", "rejected"]


def test_a_bot_gets_the_same_answer_and_nothing_is_kept(desk: Desk) -> None:
    email = _email()
    bot = desk.visit(APPLY, **{**WORDS, "email": email, "website": "https://spam.example"})
    person = desk.visit(APPLY, **{**WORDS, "email": _email()})
    assert (bot.status_code, bot.json()) == (person.status_code, person.json())
    assert email not in {r["email"] for r in desk.applications()}


def test_the_answer_does_not_say_who_has_an_account(desk: Desk) -> None:
    known = _email()
    _account(email=known, role="instructor")
    answers = [desk.visit(APPLY, **{**WORDS, "email": e}) for e in (known, _email())]
    assert [(a.status_code, a.json()) for a in answers] == [(202, {}), (202, {})]
    # The admin is told when they approve, and the application still waits.
    [row] = [r for r in desk.applications() if r["email"] == known]
    refused = desk.ask("POST", f"{APPLICATIONS}/{row['id']}/approve")
    assert (refused.status_code, refused.json()["reason"]) == (409, "already_staff")
    assert next(r for r in desk.applications() if r["id"] == row["id"])["status"] == "waiting"


@pytest.mark.parametrize(
    "wrong",
    [
        {"full_name": "M"},
        {"full_name": "<b>Mona</b>"},
        {"email": "mona"},
        {"locale": "fr"},
        {"topic": " "},
        {"about": "Hi"},
        {"link": "http://example.com/me"},
        {"link": "javascript:alert(1)"},
        {"link": "https://edurima.com@evil.example/x"},
    ],
)
def test_wrong_words_are_refused(desk: Desk, wrong: dict[str, str]) -> None:
    assert desk.visit(APPLY, **{**WORDS, "email": _email(), **wrong}).status_code == 422


def test_one_place_cannot_flood_the_admins(desk: Desk) -> None:
    codes = [desk.visit(APPLY, **{**WORDS, "email": _email()}).status_code for _ in range(6)]
    assert codes == [202] * 5 + [429]


# --- Invitations --------------------------------------------------------------------------
def test_a_student_who_is_invited_keeps_their_account(desk: Desk) -> None:
    email = _email()
    user_id = _account(email=email, full_name="Mona of before")
    # Typed with other letters: still the same address.
    invitation = desk.invite(email.upper(), "ar").json()["id"]
    [sent] = _emails("send_instructor_invitation", email)
    assert "/ar/instructor-invitation?token=" in sent["link"]
    token = _token("send_instructor_invitation", email)
    assert desk.visit(OPEN, token=token).json()["has_account"] is True
    # Whoever has the link can't change the password of an account.
    other = "another long password 77"
    assert (
        desk.visit(ACCEPT, token=token, full_name="X Y", password=other, terms=AGREED).status_code
        == 204
    )
    user = _user(email)
    assert user is not None
    assert (user.id, user.role, user.full_name) == (user_id, "instructor", "Mona of before")
    assert desk.visit("/auth/login", email=email, password=other).status_code == 401
    assert desk.visit("/auth/login", email=email, password=PASSWORD).status_code == 200
    [row] = [r for r in desk.ask("GET", INVITATIONS).json() if r["id"] == invitation]
    assert row["accepted_at"] is not None
    assert row["user_id"] == str(user_id)
    # Used up for the admin too: there is nothing to take back.
    assert desk.ask("DELETE", f"{INVITATIONS}/{invitation}").status_code == 204
    assert [action for action, *_ in _audited(invitation)] == ["instructor_invitation.send"]


def test_an_unconfirmed_account_belongs_to_who_opens_the_link(desk: Desk) -> None:
    email = _email()
    # Somebody signed up with Mona's address, but never proved that it is theirs.
    _account(email=email, email_verified_at=None, full_name="Somebody")
    assert desk.invite(email).status_code == 201
    token = _token("send_instructor_invitation", email)
    assert desk.visit(OPEN, token=token).json()["has_account"] is False
    mine = "a password only Mona knows 5"
    assert (
        desk.visit(ACCEPT, token=token, full_name="Mona", password=mine, terms=AGREED).status_code
        == 204
    )
    # The stranger's password doesn't open it.
    assert desk.visit("/auth/login", email=email, password=PASSWORD).status_code == 401
    assert desk.visit("/auth/login", email=email, password=mine).status_code == 200


def test_a_link_ends(desk: Desk) -> None:
    cancelled, expired = _email(), _email()
    ids = {email: desk.invite(email).json()["id"] for email in (cancelled, expired)}
    tokens = [_token("send_instructor_invitation", email) for email in ids]
    assert desk.ask("DELETE", f"{INVITATIONS}/{ids[cancelled]}").status_code == 204
    # An email that is still in the queue isn't sent.
    assert _emails("send_instructor_invitation", cancelled) == []
    past = datetime.now(UTC) - timedelta(minutes=1)
    _db(
        lambda s: s.execute(
            update(InstructorInvitation)
            .where(InstructorInvitation.email == expired)
            .values(expires_at=past)
        )
    )
    for token in (*tokens, "x" * 43):
        assert desk.visit(OPEN, token=token).status_code == 404
        done = desk.visit(ACCEPT, token=token, full_name="Mona", password=PASSWORD, terms=AGREED)
        assert done.status_code == 404
    assert _user(cancelled) is None
    # The admin still sees the expired one, to send it again.
    left = {r["id"]: r["expired"] for r in desk.ask("GET", INVITATIONS).json()}
    assert left[ids[expired]] is True
    assert ids[cancelled] not in left
    assert [action for action, *_ in _audited(ids[cancelled])] == [
        "instructor_invitation.send",
        "instructor_invitation.cancel",
    ]


def test_sending_again_replaces_the_link_and_keeps_the_name(desk: Desk) -> None:
    email = _email()
    desk.ask("POST", f"{APPLICATIONS}/{desk.apply(email)}/approve")
    old = _token("send_instructor_approved", email)
    again = desk.invite(email, "ar")
    assert again.json()["locale"] == "ar"
    # The first email had not left yet: only the new one goes out.
    assert _emails("send_instructor_approved", email) == []
    assert desk.visit(OPEN, token=old).status_code == 404
    new = _token("send_instructor_invitation", email)
    assert desk.visit(OPEN, token=new).json()["full_name"] == "Mona Adel"
    assert len([r for r in desk.ask("GET", INVITATIONS).json() if r["email"] == email]) == 1


def test_who_cannot_be_invited(desk: Desk) -> None:
    parent, staff, suspended = _email(), _email(), _email()
    parent_id = _account(email=parent)
    _account(email=staff, role="instructor")
    _account(email=suspended, is_active=False)
    child = {"email": None, "email_verified_at": None, "username": f"u{uuid4().hex[:10]}"}
    _account(guardian_id=parent_id, **child)
    for email, reason in ((parent, "has_children"), (staff, "already_staff")):
        refused = desk.invite(email)
        assert (refused.status_code, refused.json()["reason"]) == (409, reason)
    assert desk.invite(suspended).status_code == 409
    assert desk.invite("mona").status_code == 422


def test_somebody_who_became_a_parent_cannot_accept(desk: Desk) -> None:
    email = _email()
    user_id = _account(email=email)
    desk.invite(email)
    child = {"email": None, "email_verified_at": None, "username": f"u{uuid4().hex[:10]}"}
    _account(guardian_id=user_id, **child)
    refused = desk.visit(ACCEPT, token=_token("send_instructor_invitation", email))
    assert (refused.status_code, refused.json()["reason"]) == (409, "has_children")
    user = _user(email)
    assert user is not None
    assert user.role == "student"


# --- The two doors of the login page -----------------------------------------------------------
def test_a_student_cannot_log_in_as_an_instructor(desk: Desk) -> None:
    email = _email()
    _account(email=email)
    refused = desk.visit("/auth/login", email=email, password=PASSWORD, as_instructor=True)
    assert (refused.status_code, refused.json()["code"]) == (403, "not_instructor")
    # Said only to somebody who knows the password, and it starts no session.
    assert "set-cookie" not in refused.headers
    wrong = desk.visit("/auth/login", email=email, password="wrong", as_instructor=True)  # noqa: S106
    assert wrong.status_code == 401
    assert desk.visit("/auth/login", email=email, password=PASSWORD).status_code == 200


# --- Access, emails, and personal data ------------------------------------------------------
def test_only_admins_decide_and_invite(desk: Desk) -> None:
    application = desk.apply(_email())
    token = issue_access_token(
        desk.settings,
        user_id=_account(),
        tenant_id=DEFAULT_TENANT_ID,
        role="student",
        session_id=uuid4(),
        mfa=False,
    )
    student = {"Authorization": f"Bearer {token}"}
    for method, path, body in (
        ("GET", APPLICATIONS, {}),
        ("POST", f"{APPLICATIONS}/{application}/approve", {}),
        ("POST", f"{APPLICATIONS}/{application}/reject", {"reason": "No."}),
        ("GET", INVITATIONS, {}),
        ("POST", INVITATIONS, {"email": _email(), "locale": "en"}),
        ("DELETE", f"{INVITATIONS}/{uuid4()}", {}),
    ):
        asked = desk.client.request(method, path, json=body or None, headers=student)
        assert asked.status_code == 403
        assert desk.client.request(method, path, json=body or None).status_code == 401


def test_the_emails_say_what_happened(monkeypatch: pytest.MonkeyPatch) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    ctx: Any = JobContext.__new__(JobContext)
    base = {"email": "m@example.com", "name": "Mona", "locale": "en"}
    until = datetime(2027, 1, 24, 12, tzinfo=UTC).isoformat()
    linked = {**base, "link": "https://x/y?token=t", "expires_at": until}

    async def send() -> None:
        await handlers.send_instructor_invitation(ctx, linked)
        await handlers.send_instructor_approved(ctx, linked)
        await handlers.send_instructor_refused(
            ctx, {**base, "reason": "Add a <b>video</b>.\nThen write again."}
        )

    asyncio.run(send())
    invitation, approved, refused = mailer.sent
    for email in (invitation, approved):
        assert "24 Jan 2027" in email.text
        assert "https://x/y?token=t" in email.text
        assert "two-step" in email.text
    assert "Congratulations" in approved.subject
    assert "Add a <b>video</b>.\nThen write again." in refused.text
    assert "&lt;b&gt;video" in refused.html
    assert "/en/teach-with-us" in refused.text


def test_personal_data_and_old_rows(desk: Desk) -> None:
    mona, old = _email(), _email()
    user_id = _account(email=mona)
    for email in (mona, old):
        application = desk.apply(email)
        desk.ask("POST", f"{APPLICATIONS}/{application}/reject", reason="Not now.")
        desk.invite(email)
    # Somebody who only typed Mona's address sees nothing of hers.
    data = _db(lambda s: export_user_data(s, user_id))
    assert data["instructor_application"][0]["about"] == WORDS["about"]
    assert data["instructor_invitation"][0]["email"] == mona

    def rows(email: str) -> tuple[int, int]:
        async def count(s: Any) -> tuple[int, int]:
            a = select(InstructorApplication).where(InstructorApplication.email == email)
            i = select(InstructorInvitation).where(InstructorInvitation.email == email)
            return len(list(await s.scalars(a))), len(list(await s.scalars(i)))

        return _db(count)  # type: ignore[no-any-return]

    # Half a year later the application goes, and the invitation a while after it expired.
    async def age(s: Any) -> None:
        long_ago = datetime.now(UTC) - timedelta(days=joining.KEEP_DAYS + 1)
        await s.execute(
            update(InstructorApplication)
            .where(InstructorApplication.email == old)
            .values(decided_at=long_ago)
        )
        await s.execute(
            update(InstructorInvitation)
            .where(InstructorInvitation.email == old)
            .values(expires_at=long_ago)
        )

    _db(age)
    assert _db(joining.purge) >= 2
    assert (rows(old), rows(mona)) == ((0, 0), (1, 1))
    _db(lambda s: erase_user_data(s, user_id))
    assert rows(mona) == (0, 0)


def test_an_unconfirmed_address_shows_nobodys_application(desk: Desk) -> None:
    email = _email()
    desk.apply(email)
    stranger = _account(email=email, email_verified_at=None)
    assert not _db(lambda s: export_user_data(s, stranger)).get("instructor_application")
