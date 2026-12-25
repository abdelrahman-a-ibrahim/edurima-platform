"""A student who turns 18 makes the account their own (#412)."""

from datetime import date
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, update

from edurima.core.config import get_settings
from edurima.core.queue.models import Job, OutboxEvent
from edurima.modules.auth.models import User
from edurima.modules.auth.service import erase_account
from edurima.modules.family import handover, service
from edurima.modules.family.models import YoungStudent
from tests.conftest import requires_db
from tests.modules.test_auth import PASSWORD
from tests.modules.test_billing import _db, app_settings  # noqa: F401
from tests.modules.test_family import CHILD_PASSWORD, _add, _born, _login
from tests.modules.test_organisation_people import School, admin, school  # noqa: F401
from tests.modules.test_waitlist import make_student

pytestmark = requires_db

__all__ = ["make_student"]

NEW_PASSWORD = "Lantern-River-Gold-42"


def _turn(user_id: str, age: int) -> None:
    """Move a student's birth date, as if the years had passed."""
    born = date.fromisoformat(_born(age))
    query = update(YoungStudent).where(YoungStudent.user_id == UUID(user_id))
    _db(lambda s: s.execute(query.values(birth_date=born, grown_up_at=None)))


def _token(user_id: str) -> str | None:
    """The newest link sent for this account; None when nothing was sent."""
    query = select(OutboxEvent).where(OutboxEvent.topic == "auth.own_email_requested")
    events = _db(lambda s: s.scalars(query.order_by(OutboxEvent.id)))
    sent = [e.payload["token"] for e in events if e.payload.get("user_id") == user_id]
    return sent[-1] if sent else None


def _ask(client: Any, email: str, password: str = CHILD_PASSWORD) -> Any:
    return client.post("/me/handover", json={"email": email, "password": password})


def _confirm(client: Any, token: str | None, password: str = NEW_PASSWORD) -> Any:
    body = {"token": token, "new_password": password}
    return client.post("/auth/own-email/confirm", json=body)


@pytest.fixture
def grown(make_student: Any) -> tuple[Any, dict[str, Any], Any]:  # noqa: F811
    """A guardian, their child who is 18 now, and the child's own device."""
    guardian = make_student()
    child = _add(guardian, age=17)
    _turn(child["id"], 18)
    device = make_student().client
    assert _login(device, child["username"]).status_code == 200
    return guardian, child, device


# --- The student -------------------------------------------------------------------------
def test_the_account_becomes_the_students_own(grown: Any) -> None:
    guardian, child, device = grown
    assert device.get("/me/handover").json() == {"available": True}
    email = f"Omar.{uuid4().hex[:8]}@example.com"
    assert _ask(device, email).status_code == 202
    # Nothing changes before the link is opened.
    assert device.get("/me").json()["managed"]
    token = _token(child["id"])
    # The guardian knows the old password, so it can't stay.
    same = _confirm(device, token, CHILD_PASSWORD)
    assert (same.status_code, same.json()["reason"]) == (422, "same_as_old")
    assert _confirm(device, token).status_code == 204
    assert _confirm(device, token).status_code == 400  # once only

    assert _login(device, email, CHILD_PASSWORD).status_code == 401
    assert _login(device, email, NEW_PASSWORD).status_code == 200
    me = device.get("/me").json()
    assert (me["id"], me["managed"], me["email_verified"]) == (child["id"], False, True)
    assert device.get("/me/handover").json() == {"available": False}

    # The guardian has nothing to do with it any more: not even their own deletion.
    assert guardian.client.get("/family/children").json() == []
    url = f"/family/children/{child['id']}/password"
    assert guardian.client.put(url, json={"new_password": NEW_PASSWORD}).status_code == 404
    _db(lambda s: _erase(s, guardian.email))
    assert device.get("/me").json()["email"].lower() == email.lower()


async def _erase(session: Any, email: str) -> None:
    """The guardian's account goes, with everything that is theirs."""
    await erase_account(session, await session.scalar(select(User).where(User.email == email)))


def test_who_cannot_do_it(make_student: Any, grown: Any) -> None:  # noqa: F811
    _, child, device = grown
    # A wrong password, as from a session somebody left open.
    assert _ask(device, "new@example.com", "Not-The-Password-1").status_code == 400
    # An address with an account: the same answer, and no link.
    other = make_student()
    assert _ask(device, other.email.upper()).status_code == 202
    assert _token(child["id"]) is None

    young = make_student()
    child = _add(young, age=17)
    device = make_student().client
    _login(device, child["username"])
    assert device.get("/me/handover").json() == {"available": False}
    refused = _ask(device, "new@example.com")
    assert (refused.status_code, refused.json()["reason"]) == (403, "not_adult_student")
    # Somebody with their own account has nothing to take over.
    assert _ask(young.client, "new@example.com").status_code == 403


def test_the_address_is_taken_before_the_link_is_opened(make_student: Any, grown: Any) -> None:  # noqa: F811
    _, child, device = grown
    email = f"race.{uuid4().hex[:8]}@example.com"
    _ask(device, email)
    somebody = make_student()
    _db(lambda s: s.execute(update(User).where(User.email == somebody.email).values(email=email)))
    assert _confirm(device, _token(child["id"])).status_code == 400
    assert device.get("/me").json()["managed"]


def test_a_schools_account(school: School, make_student: Any) -> None:  # noqa: F811
    [omar] = school.accounts("Omar").json()
    user_id = str(_db(lambda s: s.scalar(select(User.id).where(User.username == omar["username"]))))
    _turn(user_id, 18)
    device = make_student().client
    assert _login(device, omar["username"], omar["password"]).status_code == 200
    email = f"grown.{uuid4().hex[:8]}@example.com"
    assert _ask(device, email, omar["password"]).status_code == 202
    assert _confirm(device, _token(user_id)).status_code == 204
    # The school can't open it, and taking the student out keeps the account.
    url = f"/organisations/{school.id}/members/{omar['member_id']}"
    assert school.manager.client.post(f"{url}/password").status_code == 403
    assert school.manager.client.delete(url).status_code == 204
    assert _login(device, email, NEW_PASSWORD).status_code == 200


# --- The guardian ------------------------------------------------------------------------
def test_the_guardian_only_sets_a_password(grown: Any) -> None:
    guardian, child, device = grown
    client, url = guardian.client, f"/family/children/{child['id']}"
    [seen] = client.get("/family/children").json()
    assert seen["adult"] and seen["active"]
    consent = {"version": service.CONSENT_VERSION, "locale": "ar"}
    for answer in (
        client.patch(url, json={"full_name": "Other"}),
        client.patch(url, json={"birth_date": _born(12)}),
        client.put(f"{url}/consent", json=consent),
        client.delete(f"{url}/consent"),
        client.get(f"{url}/export"),
        client.post(f"{url}/delete", json={"password": PASSWORD}),
    ):
        assert (answer.status_code, answer.json()["reason"]) == (409, "adult_student")
    assert client.put(f"{url}/password", json={"new_password": NEW_PASSWORD}).status_code == 204
    assert _login(device, child["username"], NEW_PASSWORD).status_code == 200


def test_the_birthday(make_student: Any) -> None:  # noqa: F811
    guardian = make_student()
    grown, stopped, young = (_add(guardian, age=17) for _ in range(3))
    guardian.client.delete(f"/family/children/{stopped['id']}/consent")
    device = make_student().client
    assert _login(device, stopped["username"]).json()["code"] == "consent_needed"
    for child in (grown, stopped):
        _turn(child["id"], 18)

    def emails() -> list[dict[str, Any]]:
        query = select(Job).where(Job.kind == "notifications.send_grown_up")
        jobs = _db(lambda s: s.scalars(query))
        return [j.payload for j in jobs if j.payload.get("email") == guardian.email]

    # One email for each, however often the task runs.
    for _ in range(2):
        _db(lambda s: handover.handle_birthdays(s, get_settings()))
        assert {e["username"] for e in emails()} == {grown["username"], stopped["username"]}
        assert len(emails()) == 2
    # The guardian's "no" doesn't count for an adult; nothing changes for the younger one.
    assert _login(device, stopped["username"]).status_code == 200
    assert not next(
        c for c in guardian.client.get("/family/children").json() if c["id"] == young["id"]
    )["adult"]
