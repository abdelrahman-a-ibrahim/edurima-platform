"""Classes and people of an organisation (#382): seats, roles, invitations, school accounts."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from edurima.core.config import DEFAULT_TENANT_ID
from edurima.core.errors import ConflictError
from edurima.core.queue.models import Job
from edurima.core.tenancy import reset_current_tenant, set_current_tenant
from edurima.modules.auth.models import User
from edurima.modules.auth.service import get_user_contact
from edurima.modules.auth.tokens import issue_access_token
from edurima.modules.family.models import YoungStudent
from edurima.modules.organisations import people, seats
from edurima.modules.organisations.agreements import get_agreement
from edurima.modules.organisations.classes import CONSENT_VERSION
from edurima.modules.organisations.models import (
    Organisation,
    OrganisationInvitation,
    OrganisationMember,
)
from edurima.modules.organisations.permissions import Access
from edurima.modules.organisations.schemas import InviteIn
from tests.conftest import TEST_DATABASE_URL, requires_db
from tests.modules.test_billing import _db, app_settings  # noqa: F401
from tests.modules.test_family import _add, _born
from tests.modules.test_family import _login as login
from tests.modules.test_lessons import _course
from tests.modules.test_organisations import (
    admin,  # noqa: F401
    agreement_form,
    new_agreement,
    new_organisation,
)
from tests.modules.test_waitlist import make_student

pytestmark = requires_db

__all__ = ["make_student"]

CONSENT = {"version": CONSENT_VERSION, "locale": "ar"}


class School:
    """An organisation with a running agreement, one class and a manager."""

    def __init__(self, staff: TestClient, new_person: Any, seats: int = 5, **fields: Any) -> None:
        self.admin = staff
        self.id = new_organisation(staff, **fields)["id"]
        self.course_id = _course()
        self.agreement = new_agreement(staff, self.id, self.course_id, seats=seats)
        self.manager = new_person()
        self.invite(staff, "manager", self.manager.email)
        join(self.manager)
        self.class_id = self.new_class("7A")

    def new_class(self, name: str, agreement_id: str | None = None) -> str:
        """Another class with the agreed course."""
        response = self.manager.client.post(
            f"/organisations/{self.id}/classes",
            json={
                "name": name,
                "agreement_id": agreement_id or self.agreement["id"],
                "course_ids": [str(self.course_id)],
            },
        )
        assert response.status_code == 201, response.text
        return response.json()["id"]  # type: ignore[no-any-return]

    def invite(self, client: TestClient, role: str, *emails: str, **fields: Any) -> Any:
        """Invite these addresses."""
        body = {
            "role": role,
            "people": [{"email": e, "full_name": f"Name {i}"} for i, e in enumerate(emails)],
            **fields,
        }
        return client.post(f"/organisations/{self.id}/invitations", json=body)

    def accounts(self, *names: str, class_id: str | None = None, **fields: Any) -> Any:
        """Accounts for students of eleven."""
        students = [{"full_name": n, "birth_date": _born(11), **fields} for n in names]
        return self.manager.client.post(
            f"/classes/{class_id or self.class_id}/accounts",
            json={"consent": CONSENT, "students": students},
        )

    def home(self, person: Any = None) -> dict[str, Any]:
        """The organisation's page, for the manager unless told otherwise."""
        response = (person or self.manager).client.get(f"/organisations/{self.id}")
        assert response.status_code == 200, response.text
        return response.json()  # type: ignore[no-any-return]

    def used(self) -> int:
        """Seats taken in the first agreement."""
        return self.home()["agreements"][0]["seats_used"]  # type: ignore[no-any-return]


@pytest.fixture
def school(admin: TestClient, make_student: Any) -> School:  # noqa: F811
    """A school with five seats."""
    return School(admin, make_student)


def join(person: Any, **body: Any) -> Any:
    """Accept the newest invitation."""
    invitation = person.client.get("/me/invitations").json()[-1]
    accepted = person.client.post(f"/me/invitations/{invitation['id']}/accept", json=body)
    # Staff can't open anything without the second step (#402).
    if invitation["role"] != "student":
        pass_second_step(person.client)
    return accepted


def pass_second_step(client: TestClient, *, passed: bool = True) -> None:
    """Go on with a session that passed the second step, or one that didn't."""
    settings = client.app.state.settings  # type: ignore[attr-defined]
    token = issue_access_token(
        settings,
        user_id=UUID(client.get("/me").json()["id"]),
        tenant_id=DEFAULT_TENANT_ID,
        role="student",
        session_id=uuid4(),
        mfa=passed,
    )
    client.headers["Authorization"] = f"Bearer {token}"


def reason(response: Any, status: int = 409) -> str:
    """Why it was refused."""
    assert response.status_code == status, response.text
    return response.json()["reason"]  # type: ignore[no-any-return]


# --- Places for staff (#413) -------------------------------------------------------------------
def _staff_limit(school: School, places: int) -> Any:
    """Our admin sets the places for teachers and managers."""
    keep = ("title", "seats", "starts_on", "ends_on", "course_ids")
    body = {**{k: school.agreement[k] for k in keep}, "staff_places": places}
    return school.admin.put(f"/admin/agreements/{school.agreement['id']}", json=body)


def test_teachers_and_managers_have_their_own_limit(
    school: School,
    make_student: Any,  # noqa: F811
) -> None:
    client, in_class = school.manager.client, {"class_id": school.class_id}
    other_class = school.new_class("7B")
    summary = school.home()["agreements"][0]
    # The manager is the first; nobody set a number, so it is twenty.
    assert (summary["staff_places"], summary["staff_used"]) == (20, 1)
    assert _staff_limit(school, 3).status_code == 200

    teacher = make_student()
    assert school.invite(client, "teacher", teacher.email, **in_class).status_code == 204
    # The same person for a second class takes no other place, waiting or joined.
    assert school.invite(client, "teacher", teacher.email, class_id=other_class).status_code == 204
    assert school.home()["agreements"][0]["staff_used"] == 2
    # In one class, with the other invitation still waiting: one person all the same.
    assert join(teacher).status_code == 204
    assert school.home()["agreements"][0]["staff_used"] == 2
    assert join(teacher).status_code == 204
    assert school.home()["agreements"][0]["staff_used"] == 2

    assert school.invite(client, "manager", "second@example.com").status_code == 204
    # Full: for teachers, for managers, and for a teacher who has no class yet.
    full = "no_staff_places"
    assert reason(school.invite(client, "teacher", "third@example.com", **in_class)) == full
    assert reason(school.invite(client, "manager", "third@example.com")) == full
    spare = make_student()
    assert school.invite(client, "teacher", spare.email).status_code == 204
    assert join(spare).status_code == 204
    [member] = [p for p in school.home()["staff"] if not p["class_ids"] and p["role"] == "teacher"]
    url = f"/classes/{school.class_id}/members"
    assert reason(client.post(url, json={"member_ids": [member["member_id"]]})) == full
    # Students still have their seats, and a smaller number than today's is refused.
    assert school.invite(client, "student", "kid@example.com", **in_class).status_code == 204
    assert reason(_staff_limit(school, 2)) == full


def test_managers_invited_at_the_same_moment_share_the_last_place(
    school: School,
    app_settings: Any,  # noqa: F811
) -> None:
    """Each request locks the agreement, though a manager belongs to no class."""
    assert _staff_limit(school, 3).status_code == 200
    manager_id = UUID(school.manager.client.get("/me").json()["id"])

    async def invite(session: AsyncSession, email: str) -> None:
        organisation = await session.get_one(Organisation, UUID(school.id))
        access = Access(organisation, manager_id, manager=True, admin=False)
        body = InviteIn.model_validate(
            {"role": "manager", "people": [{"email": email, "full_name": "Boss"}]}
        )
        await people.invite(session, app_settings, access, body)

    emails = [f"boss{n}@example.com" for n in range(5)]
    results = asyncio.run(
        _each_in_its_own_transaction([lambda s, e=e: invite(s, e) for e in emails])  # type: ignore[misc]
    )
    assert [r for r in results if r and not isinstance(r, ConflictError)] == []
    assert [r.extra["reason"] for r in results if isinstance(r, ConflictError)] == [
        "no_staff_places"
    ] * 3
    assert school.home()["agreements"][0]["staff_used"] == 3


# --- The second step (#402) ----------------------------------------------------------------------
def test_staff_need_the_second_step(
    school: School,
    make_student: Any,  # noqa: F811
) -> None:
    teacher, stranger = make_student(), make_student()
    school.invite(school.manager.client, "teacher", teacher.email, class_id=school.class_id)
    assert join(teacher).status_code == 204
    pages = [
        f"/organisations/{school.id}",
        f"/organisations/{school.id}/progress",
        f"/organisations/{school.id}/progress.csv",
        f"/classes/{school.class_id}",
        f"/classes/{school.class_id}/progress",
        f"/classes/{school.class_id}/progress.csv",
    ]
    for person in (school.manager, teacher):
        assert {person.client.get(p).status_code for p in pages} == {200}
        pass_second_step(person.client, passed=False)
        refused = [person.client.get(p) for p in pages]
        assert {(r.status_code, r.json()["code"]) for r in refused} == {(403, "second_step_needed")}
        # They still see where they work, so the page can send them to set it up.
        mine = person.client.get("/me/organisations").json()
        assert [o["id"] for o in mine] == [school.id]
    # Nothing can be changed either.
    assert school.accounts("Omar").status_code == 403
    # Other people learn nothing: the same answer as for an organisation that doesn't exist.
    assert {stranger.client.get(p).status_code for p in pages} == {404}


# --- Roles ---------------------------------------------------------------------------------------
def test_an_invited_manager_sees_only_their_organisation(
    school: School,
    make_student: Any,  # noqa: F811
) -> None:
    mine = school.manager.client.get("/me/organisations").json()
    assert [(o["id"], o["manager"]) for o in mine] == [(school.id, True)]
    home = school.home()
    assert [c["name"] for c in home["classes"]] == ["7A"]
    assert home["agreements"][0]["courses"][0]["id"] == str(school.course_id)
    # What we wrote about the agreement stays with us.
    assert "notes" not in home["agreements"][0]
    other = new_organisation(school.admin)["id"]
    for person, organisation in ((school.manager, other), (make_student(), school.id)):
        assert person.client.get(f"/organisations/{organisation}").status_code == 404
        assert person.client.get(f"/admin/organisations/{organisation}").status_code == 403


def test_a_teacher_sees_only_their_classes(school: School, make_student: Any) -> None:  # noqa: F811
    teacher = make_student()
    second = school.new_class("7B")
    school.invite(school.manager.client, "teacher", teacher.email, class_id=second)
    join(teacher)
    student = school.accounts("Omar", class_id=second).json()[0]
    school.accounts("Laila")

    home = school.home(teacher)
    assert [c["name"] for c in home["classes"]] == ["7B"]
    assert (home["agreements"], home["staff"], home["invitations"]) == ([], [], [])
    detail = teacher.client.get(f"/classes/{second}").json()
    assert not detail["manager"] and {p["full_name"] for p in detail["people"]} >= {"Omar"}
    assert teacher.client.get(f"/classes/{school.class_id}").status_code == 404

    # They look, and help with a forgotten password; the rest is the manager's.
    client, base = teacher.client, f"/organisations/{school.id}"
    assert client.put(f"/classes/{second}", json={"name": "X"}).status_code == 403
    assert client.delete(f"/classes/{second}").status_code == 403
    assert client.delete(f"{base}/members/{student['member_id']}").status_code == 403
    assert school.invite(client, "student", "a@example.com", class_id=second).status_code == 403
    assert client.post(f"{base}/members/{student['member_id']}/password").status_code == 200
    laila = next(
        p
        for p in school.manager.client.get(f"/classes/{school.class_id}").json()["people"]
        if p["full_name"] == "Laila"
    )
    assert client.post(f"{base}/members/{laila['member_id']}/password").status_code == 404


def test_students_and_archived_organisations(school: School, make_student: Any) -> None:  # noqa: F811
    student = make_student()
    school.invite(school.manager.client, "student", student.email, class_id=school.class_id)
    assert join(student, birth_date=_born(16)).status_code == 204
    # Learning somewhere gives no look behind the scenes.
    assert student.client.get("/me/organisations").json() == []
    assert student.client.get(f"/organisations/{school.id}").status_code == 404
    assert student.client.get(f"/classes/{school.class_id}").status_code == 404

    school.admin.post(f"/admin/agreements/{school.agreement['id']}/end")
    body = {"name": "Nile", "org_type": "school", "archived": True}
    assert school.admin.put(f"/admin/organisations/{school.id}", json=body).status_code == 200
    assert school.manager.client.get(f"/organisations/{school.id}").status_code == 404
    assert school.manager.client.get("/me/organisations").json() == []


# --- Classes -------------------------------------------------------------------------------------
def test_a_class_studies_only_agreed_courses(school: School) -> None:
    client, url = school.manager.client, f"/classes/{school.class_id}"
    body = {"name": "7A", "course_ids": [str(_course())]}
    assert reason(client.put(url, json=body)) == "course_not_agreed"
    # When the agreement loses the course, so does the class.
    second = _course()
    agreement = f"/admin/agreements/{school.agreement['id']}"
    school.admin.put(agreement, json=agreement_form(second, seats=5))
    assert client.get(url).json()["course_ids"] == []
    assert client.put(url, json={"name": "8A", "course_ids": [str(second)]}).json()["name"] == "8A"


def test_a_class_with_students_is_not_deleted(school: School) -> None:
    [omar] = school.accounts("Omar").json()
    client, url = school.manager.client, f"/classes/{school.class_id}"
    assert reason(client.delete(url)) == "class_not_empty"
    assert client.delete(f"{url}/members/{omar['member_id']}").status_code == 204
    # Without a class the student holds no seat, and can come back.
    home = school.home()
    assert [p["full_name"] for p in home["without_class"]] == ["Omar"] and school.used() == 0
    client.post(f"{url}/members", json={"member_ids": [omar["member_id"]]})
    assert school.used() == 1
    client.delete(f"{url}/members/{omar['member_id']}")
    assert client.delete(url).status_code == 204


def test_nothing_is_added_once_the_agreement_is_over(school: School, make_student: Any) -> None:  # noqa: F811
    late = make_student()
    school.invite(school.manager.client, "student", late.email, class_id=school.class_id)
    school.admin.post(f"/admin/agreements/{school.agreement['id']}/end")
    client = school.manager.client
    body = {"name": "New", "agreement_id": school.agreement["id"]}
    answers = [
        client.post(f"/organisations/{school.id}/classes", json=body),
        school.accounts("Omar"),
        school.invite(client, "student", "a@example.com", class_id=school.class_id),
        join(late, birth_date=_born(16)),
    ]
    assert {reason(a) for a in answers} == {"agreement_not_active"}


# --- Seats ---------------------------------------------------------------------------------------
def test_seats_never_go_over_the_agreement(school: School) -> None:
    client = school.manager.client
    assert school.accounts("A", "B", "C").status_code == 201
    invite = ("student", "one@example.com", "two@example.com")
    assert school.invite(client, *invite, class_id=school.class_id).status_code == 204
    # Three students and two invitations: full. Nothing of a refused request stays.
    assert school.used() == 5
    assert reason(school.accounts("D")) == "no_seats"
    assert reason(school.invite(client, "student", "x@example.com", class_id=school.class_id)) == (
        "no_seats"
    )
    assert school.used() == 5
    # The same people again take no more.
    assert school.invite(client, *invite, class_id=school.class_id).status_code == 204
    assert school.used() == 5
    # Neither do teachers, nor a second class for a student who has a seat.
    assert school.invite(client, "teacher", "t@example.com").status_code == 204
    member = client.get(f"/classes/{school.class_id}").json()["people"][0]["member_id"]
    second = school.new_class("7B")
    url = f"/classes/{second}/members"
    assert client.post(url, json={"member_ids": [member]}).status_code == 204
    assert school.used() == 5
    # We can't sell fewer seats than are taken.
    form = agreement_form(school.course_id, seats=4)
    answer = school.admin.put(f"/admin/agreements/{school.agreement['id']}", json=form)
    assert reason(answer) == "no_seats"
    # An invitation taken back frees its seat.
    waiting = next(i for i in school.home()["invitations"] if i["role"] == "student")
    client.delete(f"/organisations/{school.id}/invitations/{waiting['id']}")
    assert school.used() == 4


async def _each_in_its_own_transaction(
    jobs: list[Callable[[AsyncSession], Awaitable[Any]]],
) -> list[Any]:
    """Run all at once, as separate requests would; errors are returned."""
    engine = create_async_engine(TEST_DATABASE_URL, pool_size=len(jobs))
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def one(job: Callable[[AsyncSession], Awaitable[Any]]) -> Any:
        async with maker() as session, session.begin():
            return await job(session)

    token = set_current_tenant(DEFAULT_TENANT_ID)
    try:
        return await asyncio.gather(*(one(j) for j in jobs), return_exceptions=True)
    finally:
        reset_current_tenant(token)
        await engine.dispose()


def test_requests_at_the_same_moment_share_the_last_seats(
    school: School,
    make_student: Any,  # noqa: F811
) -> None:
    ids = [UUID(a["member_id"]) for a in school.accounts("A", "B", "C", "D", "E").json()]
    client = school.manager.client
    for member in ids:
        client.delete(f"/classes/{school.class_id}/members/{member}")
    agreement_id = UUID(school.agreement["id"])
    form = agreement_form(school.course_id, seats=2)
    school.admin.put(f"/admin/agreements/{agreement_id}", json=form)

    async def add(session: AsyncSession, member: UUID) -> None:
        """What ``add_to_class`` does, slowed down so that the requests overlap."""
        agreement = await get_agreement(session, agreement_id)
        await people._put_in_class(session, UUID(school.class_id), {member})
        await asyncio.sleep(0.05)
        await seats.check_room(session, agreement)

    results = asyncio.run(
        _each_in_its_own_transaction([lambda s, m=m: add(s, m) for m in ids])  # type: ignore[misc]
    )
    assert sum(isinstance(r, ConflictError) for r in results) == 3
    assert school.used() == 2


# --- Invitations ---------------------------------------------------------------------------------
def test_only_the_owner_of_the_email_can_answer(school: School, make_student: Any) -> None:  # noqa: F811
    invited, somebody = make_student(), make_student()
    school.invite(school.manager.client, "student", invited.email.upper(), class_id=school.class_id)
    [invitation] = invited.client.get("/me/invitations").json()
    assert invitation["ask_student"] and invitation["ask_birth_date"]
    assert somebody.client.get("/me/invitations").json() == []
    url = f"/me/invitations/{invitation['id']}"
    assert somebody.client.post(f"{url}/accept", json={}).status_code == 404
    assert somebody.client.delete(url).status_code == 404

    assert reason(invited.client.post(f"{url}/accept", json={}), 400) == "birth_date_needed"
    young = invited.client.post(f"{url}/accept", json={"birth_date": _born(14)})
    assert reason(young) == "guardian_buys"
    adult = invited.client.post(f"{url}/accept", json={"birth_date": _born(40)})
    assert reason(adult) == "choose_student"
    assert school.used() == 1
    assert invited.client.post(f"{url}/accept", json={"birth_date": _born(16)}).status_code == 204
    # The seat of the invitation became the student's.
    assert school.used() == 1 and invited.client.get("/me/invitations").json() == []
    assert invited.client.post(f"{url}/accept", json={}).status_code == 404


def test_a_guardian_lets_a_child_join(school: School, make_student: Any) -> None:  # noqa: F811
    guardian, stranger = make_student(), make_student()
    child = _add(guardian)
    school.invite(school.manager.client, "student", guardian.email, class_id=school.class_id)
    assert join(guardian, student_id=_add(stranger)["id"]).status_code == 404
    # Without the guardian's agreement the child joins nothing.
    guardian.client.delete(f"/family/children/{child['id']}/consent")
    assert reason(join(guardian, student_id=child["id"])) == "stopped"
    consent = guardian.client.get("/family/rules").json()["consent_version"]
    guardian.client.put(
        f"/family/children/{child['id']}/consent", json={"version": consent, "locale": "ar"}
    )
    assert join(guardian, student_id=child["id"]).status_code == 204
    [person] = [
        p
        for p in school.manager.client.get(f"/classes/{school.class_id}").json()["people"]
        if p["role"] == "student"
    ]
    # The school sees the name and the login, not the guardian's email.
    assert (person["full_name"], person["email"]) == ("Omar", "")
    assert person["username"] == child["username"] and not person["school_account"]
    url = f"/organisations/{school.id}/members/{person['member_id']}"
    assert reason(school.manager.client.post(f"{url}/password"), 403) == "not_school_account"
    # Leaving the school doesn't touch the account.
    assert school.manager.client.delete(url).status_code == 204
    assert guardian.client.get("/family/children").json()[0]["active"]


def test_a_company_asks_nobody_for_their_age(admin: TestClient, make_student: Any) -> None:  # noqa: F811
    company = School(admin, make_student, org_type="company")
    learner = make_student()
    company.invite(company.manager.client, "student", learner.email, class_id=company.class_id)
    assert not learner.client.get("/me/invitations").json()[0]["ask_student"]
    assert join(learner).status_code == 204
    assert reason(company.accounts("Omar"), 403) == "schools_only"


def test_declining_and_expiry_free_the_seat(school: School, make_student: Any) -> None:  # noqa: F811
    first, second = make_student(), make_student()
    school.invite(
        school.manager.client, "student", first.email, second.email, class_id=school.class_id
    )
    [invitation] = first.client.get("/me/invitations").json()
    assert first.client.delete(f"/me/invitations/{invitation['id']}").status_code == 204
    assert school.used() == 1
    _db(
        lambda s: s.execute(
            update(OrganisationInvitation)
            .where(OrganisationInvitation.email == second.email)
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    )
    assert school.used() == 0 and second.client.get("/me/invitations").json() == []
    assert _db(people.purge_invitations) >= 1


def test_the_email_says_who_invites_and_links_to_the_page(school: School) -> None:
    email = "mona.invited@example.com"
    school.invite(school.manager.client, "student", email, class_id=school.class_id)
    kind = "notifications.send_organisation_invitation"
    jobs = _db(lambda s: s.scalars(select(Job).where(Job.kind == kind)))
    payload = [j.payload for j in jobs if j.payload["email"] == email][-1]
    assert (payload["organisation"], payload["class_name"]) == ("Nile School", "7A")
    assert payload["link"].endswith("/join")


def test_an_email_that_waits_is_sent_once_or_not_at_all(school: School) -> None:
    """The email can wait for days (#414): it follows what happens to the invitation."""
    kind, client = "notifications.send_organisation_invitation", school.manager.client

    def waiting(email: str) -> int:
        jobs = _db(lambda s: s.scalars(select(Job).where(Job.kind == kind)))
        return sum(j.payload.get("email") == email for j in jobs)

    # Invited twice: only the newer email stays.
    for _ in range(2):
        school.invite(client, "student", "twice@example.com", class_id=school.class_id)
    school.invite(client, "student", "stays@example.com", class_id=school.class_id)
    assert (waiting("twice@example.com"), waiting("stays@example.com")) == (1, 1)
    # Taken back: no email about an invitation that doesn't exist.
    sent = school.home()["invitations"]
    [invitation] = [i for i in sent if i["email"] == "twice@example.com"]
    client.delete(f"/organisations/{school.id}/invitations/{invitation['id']}")
    assert (waiting("twice@example.com"), waiting("stays@example.com")) == (0, 1)


# --- Accounts a school makes ---------------------------------------------------------------------
def test_a_school_makes_accounts_and_the_student_logs_in(
    school: School,
    make_student: Any,  # noqa: F811
) -> None:
    [omar, laila] = school.accounts("Omar", "ليلى").json()
    assert omar["username"] != laila["username"] and omar["password"] != laila["password"]
    device = make_student().client
    assert login(device, omar["username"], omar["password"]).status_code == 200
    me = device.get("/me").json()
    assert me["managed"] and me["email"] is None
    # The account is the school's: no new name, no deletion, nothing to buy.
    assert device.patch("/me", json={"full_name": "X"}).status_code == 409
    gone = device.post("/me/delete", json={"password": omar["password"]})
    assert gone.status_code in (404, 405, 409)

    member = _db(lambda s: s.get(OrganisationMember, UUID(omar["member_id"])))
    assert member.consent_version == CONSENT_VERSION and member.consent_by is not None
    contact = _db(lambda s: get_user_contact(s, member.user_id))
    assert contact.email == ""

    url = f"/organisations/{school.id}/members/{omar['member_id']}/password"
    new = school.manager.client.post(url).json()
    assert device.get("/me").status_code in (200, 401)  # the access token lives on for minutes
    assert login(device, omar["username"], omar["password"]).status_code == 401
    assert login(device, omar["username"], new["password"]).status_code == 200


def test_refused_accounts_leave_nothing(school: School) -> None:
    client, url = school.manager.client, f"/classes/{school.class_id}/accounts"

    def send(*students: dict[str, Any], version: str = CONSENT_VERSION) -> Any:
        consent = {"version": version, "locale": "ar"}
        return client.post(url, json={"consent": consent, "students": list(students)})

    good = {"full_name": "Omar", "birth_date": _born(11)}
    assert reason(send(good, version="old")) == "consent_text_changed"
    too_young = send(good, {"full_name": "Nour", "birth_date": _born(7)})
    assert reason(too_young, 400) == "age_out_of_range"
    assert too_young.json()["students"] == ["Nour"]
    name = {"username": f"omar.{uuid4().hex[:10]}"}
    assert reason(send({**good, **name}, {**good, **name})) == "username_twice"
    assert send({**good, **name}).status_code == 201
    taken = send(good, {**good, **name})
    assert reason(taken) == "username_taken" and taken.json()["usernames"] == [name["username"]]
    assert client.post(url, json={"students": [good]}).status_code == 422
    assert school.used() == 1


def test_removing_a_schools_account_erases_it(school: School) -> None:
    [omar] = school.accounts("Omar").json()
    user_id = _db(lambda s: s.get(OrganisationMember, UUID(omar["member_id"]))).user_id
    url = f"/organisations/{school.id}/members/{omar['member_id']}"
    assert school.manager.client.delete(url).status_code == 204
    user = _db(lambda s: s.get(User, user_id))
    assert user.deleted_at is not None and (user.username, user.full_name) == (None, "")
    births = select(func.count()).where(YoungStudent.user_id == user_id)
    assert _db(lambda s: s.scalar(births)) == 0
    # Managers can't lock themselves out.
    me = next(p for p in school.home()["staff"] if p["role"] == "manager")
    url = f"/organisations/{school.id}/members/{me['member_id']}"
    assert reason(school.manager.client.delete(url)) == "yourself"


def test_personal_data(school: School, make_student: Any) -> None:  # noqa: F811
    student = make_student()
    client = school.manager.client
    school.invite(client, "student", student.email, class_id=school.class_id)
    join(student, birth_date=_born(16))
    school.invite(client, "teacher", student.email)
    data = student.client.get("/me/export").json()
    assert data["organisations"][0]["organisation"] == "Nile School"
    assert data["organisations"][0]["classes"] == ["7A"]
    assert data["organisation_invitations"][0]["role"] == "teacher"


def test_what_our_admins_do_is_in_the_log_without_names(school: School) -> None:
    school.invite(school.admin, "teacher", "secret.person@example.com")
    url = f"/admin/audit-log?target_type=organisation&target_id={school.id}"
    log = school.admin.get(url).json()
    assert log[0]["action"] == "organisation.invite" and "secret.person" not in str(log)
    # What the school does itself isn't our admins' log.
    before = len(log)
    school.invite(school.manager.client, "teacher", "other@example.com")
    assert len(school.admin.get(url).json()) == before


def test_random_passwords_are_long_enough() -> None:
    made = {people.new_password() for _ in range(50)}
    assert len(made) == 50 and all(len(p) == 14 for p in made)
