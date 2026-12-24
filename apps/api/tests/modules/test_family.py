"""Children's accounts, their guardians and consent (#373)."""

from datetime import date
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, update

from edurima.modules.auth.models import RefreshToken, User
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.family import service
from edurima.modules.family.models import ConsentRecord, YoungStudent
from tests.conftest import requires_db
from tests.modules.test_auth import PASSWORD
from tests.modules.test_billing import _db
from tests.modules.test_waitlist import make_student

pytestmark = requires_db

__all__ = ["make_student"]  # the fixture, re-used from the waitlist tests

CHILD_PASSWORD = "Kettle-Orbit-Blue-17"
CONSENT = {"version": service.CONSENT_VERSION, "locale": "ar"}


def _born(age: int) -> str:
    """A birth date that makes someone ``age`` years old today."""
    day = service.today()
    return date(day.year - age, day.month, min(day.day, 28)).isoformat()


def _child(age: int = 11, **changes: Any) -> dict[str, Any]:
    """A valid request to add a child."""
    return {
        "full_name": "Omar",
        "birth_date": _born(age),
        "username": f"omar.{uuid4().hex[:10]}",
        "password": CHILD_PASSWORD,
        "consent": CONSENT,
    } | changes


def _add(guardian: Any, **changes: Any) -> dict[str, Any]:
    """Add a child and return it."""
    response = guardian.client.post("/family/children", json=_child(**changes))
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def _login(client: Any, username: str, password: str = CHILD_PASSWORD) -> Any:
    """Log in with a username, on a client nobody else uses."""
    client.cookies.clear()
    response = client.post("/auth/login", json={"email": username, "password": password})
    client.headers["X-CSRF-Token"] = client.cookies.get("edurima_csrf") or ""
    return response


# --- Ages --------------------------------------------------------------------------------
def test_age_changes_on_the_birthday() -> None:
    assert service.age_on(date(2012, 6, 10), date(2027, 6, 9)) == 14
    assert service.age_on(date(2012, 6, 10), date(2027, 6, 10)) == 15
    # Born on 29 February: a year older on 1 March in an ordinary year.
    assert service.age_on(date(2012, 2, 29), date(2027, 2, 28)) == 14
    assert service.age_on(date(2012, 2, 29), date(2027, 3, 1)) == 15


def test_rules_are_public(make_student: Any) -> None:
    client = make_student().client
    client.cookies.clear()
    rules = client.get("/family/rules").json()
    assert rules["consent_age"] == 15 and (rules["youngest"], rules["oldest"]) == (9, 17)
    assert rules["consent_version"] == service.CONSENT_VERSION


# --- Adding a child --------------------------------------------------------------------------
def test_a_child_logs_in_with_the_username(make_student: Any) -> None:
    guardian, device = make_student(), make_student()
    child = _add(guardian)
    assert child["age"] == 11 and child["active"] and child["consent_at"]
    assert [c["id"] for c in guardian.client.get("/family/children").json()] == [child["id"]]

    # Capital letters don't matter, as with an email.
    login = _login(device.client, child["username"].upper())
    assert login.status_code == 200, login.text
    me = device.client.get("/me").json()
    assert me["email"] is None and me["username"] == child["username"] and me["managed"]


@pytest.mark.parametrize(
    ("changes", "status", "reason"),
    [
        ({"consent": None}, 400, "consent_missing"),
        ({"consent": {"version": "2020-01-01", "locale": "ar"}}, 409, "consent_text_changed"),
        ({"age": 8}, 400, "age_out_of_range"),
        ({"age": 18}, 400, "age_out_of_range"),
    ],
)
def test_refusals(make_student: Any, changes: dict[str, Any], status: int, reason: str) -> None:
    response = make_student().client.post("/family/children", json=_child(**changes))
    assert response.status_code == status and response.json()["reason"] == reason


def test_username_rules(make_student: Any) -> None:
    client = make_student().client
    taken = _add(make_student())["username"]
    response = client.post("/family/children", json=_child(username=taken))
    assert response.status_code == 409 and response.json()["reason"] == "username_taken"
    # An "@" would make it look like an email at the login.
    for bad in ("a@b.com", "ab", "omar ali", "عمر"):
        assert client.post("/family/children", json=_child(username=bad)).status_code == 422


def test_there_is_a_limit_of_children(make_student: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "MAX_CHILDREN", 1)
    guardian = make_student()
    _add(guardian)
    response = guardian.client.post("/family/children", json=_child())
    assert response.status_code == 409 and response.json()["reason"] == "too_many_children"


def test_staff_and_visitors_cannot_add_children(make_student: Any) -> None:
    staff = make_student()
    _db(lambda s: s.execute(update(User).where(User.email == staff.email).values(role="admin")))
    response = staff.client.post("/family/children", json=_child())
    assert response.status_code == 409 and response.json()["code"] == "staff_account"
    staff.client.cookies.clear()
    assert staff.client.get("/family/children").status_code == 401


# --- Consent ------------------------------------------------------------------------------
def test_withdrawing_signs_the_child_out_until_the_guardian_agrees(make_student: Any) -> None:
    guardian, device = make_student(), make_student()
    child = _add(guardian)
    assert _login(device.client, child["username"]).status_code == 200

    url = f"/family/children/{child['id']}/consent"
    stopped = guardian.client.delete(url).json()
    assert not stopped["active"] and stopped["consent_at"] is None
    # The open session ends, and a new login says why.
    assert device.client.post("/auth/refresh").status_code in (401, 403)
    assert _login(device.client, child["username"]).json()["code"] == "consent_needed"
    # A wrong password learns nothing about the account.
    wrong = _login(device.client, child["username"], "Not-The-Password-1")
    assert wrong.json()["code"] == "invalid_credentials"

    old = guardian.client.put(url, json=CONSENT | {"version": "2020-01-01"})
    assert old.status_code == 409
    assert guardian.client.put(url, json=CONSENT).json()["active"]
    assert _login(device.client, child["username"]).status_code == 200
    # Every answer is kept.
    actions = _db(
        lambda s: s.scalars(
            select(ConsentRecord.action)
            .where(ConsentRecord.student_id == UUID(child["id"]))
            .order_by(ConsentRecord.id)
        )
    )
    assert list(actions) == ["given", "withdrawn", "given"]


def test_from_the_consent_age_no_agreement_is_needed(make_student: Any) -> None:
    guardian = make_student()
    child = _add(guardian, age=15, consent=None)
    assert child["active"] and child["consent_at"] is None
    # A corrected birth date brings the rule back.
    url = f"/family/children/{child['id']}"
    younger = guardian.client.patch(url, json={"birth_date": _born(14), "full_name": "Omar A."})
    assert not younger.json()["active"] and younger.json()["full_name"] == "Omar A."
    assert guardian.client.patch(url, json={"birth_date": _born(16)}).json()["active"]


# --- Whose child it is ------------------------------------------------------------------------
def test_other_people_cannot_touch_the_child(make_student: Any) -> None:
    child, stranger = _add(make_student()), make_student().client
    url = f"/family/children/{child['id']}"
    assert stranger.get("/family/children").json() == []
    answers = [
        stranger.patch(url, json={"full_name": "X"}),
        stranger.put(f"{url}/password", json={"new_password": "Another-Orbit-Blue-18"}),
        stranger.put(f"{url}/consent", json=CONSENT),
        stranger.delete(f"{url}/consent"),
        stranger.get(f"{url}/export"),
        stranger.post(f"{url}/delete", json={"password": PASSWORD}),
    ]
    assert [a.status_code for a in answers] == [404] * len(answers)


def test_a_child_cannot_change_who_they_are(make_student: Any) -> None:
    device = make_student().client
    child = _add(make_student())
    _login(device, child["username"])
    answers = [
        device.post("/me/delete", json={"password": CHILD_PASSWORD}),
        device.patch("/me", json={"full_name": "Somebody"}),
        device.post("/family/children", json=_child()),
    ]
    assert [(a.status_code, a.json()["code"]) for a in answers] == [(409, "managed_account")] * 3
    assert device.patch("/me", json={"locale": "en"}).status_code == 200


def test_a_new_password_signs_the_child_out(make_student: Any) -> None:
    guardian, device = make_student(), make_student().client
    child = _add(guardian)
    _login(device, child["username"])
    url = f"/family/children/{child['id']}/password"
    new = "Another-Orbit-Blue-18"
    assert guardian.client.put(url, json={"new_password": new}).status_code == 204
    assert device.post("/auth/refresh").status_code == 401
    assert _login(device, child["username"]).status_code == 401
    assert _login(device, child["username"], new).status_code == 200


def test_messages_go_to_the_guardian(make_student: Any) -> None:
    guardian = make_student()
    child_id = UUID(_add(guardian)["id"])
    contacts = _db(lambda s: get_user_contacts(s, {child_id}))
    assert contacts[child_id].email == guardian.email
    assert contacts[child_id].full_name == "Omar"


# --- Data -----------------------------------------------------------------------------------
def test_the_guardian_downloads_the_childs_data(make_student: Any) -> None:
    guardian = make_student()
    child = _add(guardian)
    response = guardian.client.get(f"/family/children/{child['id']}/export")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["account"]["username"] == child["username"]
    assert data["young_student"]["birth_date"] == child["birth_date"]
    assert data["guardian_consents"][0]["action"] == "given"
    assert "argon2" not in response.text


def _left(child_id: str) -> tuple[User, int]:
    """The child's account row and how many rows still describe them."""

    async def read(s: Any) -> tuple[User, int]:
        found = 0
        for model, column in (
            (YoungStudent, YoungStudent.user_id),
            (ConsentRecord, ConsentRecord.student_id),
            (RefreshToken, RefreshToken.user_id),
        ):
            query = select(func.count()).select_from(model).where(column == UUID(child_id))
            found += await s.scalar(query)
        return await s.get(User, UUID(child_id)), found

    return _db(read)  # type: ignore[no-any-return]


def test_the_guardian_erases_the_child_with_their_own_password(make_student: Any) -> None:
    guardian = make_student()
    child, brother = _add(guardian), _add(guardian, full_name="Ali")
    url = f"/family/children/{child['id']}/delete"
    assert guardian.client.post(url, json={"password": CHILD_PASSWORD}).status_code == 400
    assert guardian.client.post(url, json={"password": PASSWORD}).status_code == 204
    account, rows = _left(child["id"])
    assert account.username is None and account.full_name == "" and not account.is_active
    assert rows == 0
    # The guardian and the other child are untouched.
    assert [c["id"] for c in guardian.client.get("/family/children").json()] == [brother["id"]]


def test_deleting_the_guardian_erases_the_children(make_student: Any) -> None:
    guardian = make_student()
    child = _add(guardian)
    assert guardian.client.post("/me/delete", json={"password": PASSWORD}).status_code == 204
    account, rows = _left(child["id"])
    assert account.guardian_id is None and not account.is_active and rows == 0


# --- Admin -------------------------------------------------------------------------------------
def test_the_admin_sees_young_students(make_student: Any) -> None:
    guardian = make_student()
    first, second = _add(guardian), _add(guardian, age=16, consent=None)
    assert guardian.client.get("/admin/young-students").status_code == 403
    rows = _db(lambda s: service.list_young(s, limit=1, before_id=None))
    assert [str(r.id) for r in rows] == [second["id"]]
    assert rows[0].email == guardian.email and rows[0].managed and rows[0].consent_at is None
    page = _db(lambda s: service.list_young(s, limit=1, before_id=UUID(second["id"])))
    assert str(page[0].id) == first["id"] and page[0].consent_version == service.CONSENT_VERSION
