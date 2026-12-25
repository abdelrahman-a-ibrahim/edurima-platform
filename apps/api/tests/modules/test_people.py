"""The admin's people page (#422): search, one person, suspend, sign out and roles."""

from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import Settings
from edurima.modules.auth.models import RefreshToken, User
from edurima.modules.cohorts.models import CohortInstructor
from tests.conftest import requires_db
from tests.modules.test_auth import _login
from tests.modules.test_billing import (  # noqa: F401
    _admin_headers,
    _db,
    app_settings,
)
from tests.modules.test_refunds import _paid
from tests.modules.test_series_sales import _group
from tests.modules.test_waitlist import make_student  # noqa: F401

pytestmark = requires_db


class Panel:
    """The admin's side: calls with an admin's token."""

    def __init__(self, client: TestClient, settings: Settings) -> None:
        self.client, self.headers = client, _admin_headers(settings)

    def get(self, path: str = "", **params: Any) -> Any:
        """GET /admin/people…"""
        return self.client.get(f"/admin/people{path}", params=params, headers=self.headers)

    def do(self, user_id: UUID, action: str, **body: Any) -> Any:
        """One of the actions on a person."""
        if action == "role":
            return self.client.put(f"/admin/people/{user_id}/role", json=body, headers=self.headers)
        return self.client.post(
            f"/admin/people/{user_id}/{action}", json=body or None, headers=self.headers
        )


def _id(email: str) -> UUID:
    """The account of this address."""
    user_id: UUID = _db(lambda s: s.scalar(select(User.id).where(User.email == email)))
    return user_id


def _set(user_id: UUID, **values: Any) -> None:
    """Change an account directly."""
    _db(lambda s: s.execute(update(User).where(User.id == user_id).values(**values)))


@pytest.fixture
def panel(make_student: Any, app_settings: Settings) -> Panel:  # noqa: F811
    """An admin at the panel."""
    return Panel(make_student().client, app_settings)


def test_search_by_name_email_and_role(panel: Panel, make_student: Any) -> None:  # noqa: F811
    one, two = make_student(), make_student()
    tag = uuid4().hex[:8]
    first, second = _id(one.email), _id(two.email)
    _set(first, full_name=f"Mona 100%_{tag}")
    _set(second, full_name=f"Omar {tag}")

    def found(**params: Any) -> list[str]:
        """Ids of the accounts in the answer."""
        return [p["id"] for p in panel.get(**params).json()]

    # Newest first, any case; "%" and "_" are ordinary characters.
    assert found(q=tag.upper()) == [str(second), str(first)]
    assert found(q=f"100%_{tag}") == [str(first)]
    assert found(q=f"100xx{tag}") == []
    assert found(q=one.email.upper()) == [str(first)]
    assert found(q=tag, limit=1, before=str(second)) == [str(first)]
    assert found(q=tag, role="instructor") == []
    # A deleted account doesn't show, in the list or on its page.
    _set(first, deleted_at=User.created_at)
    assert found(q=tag) == [str(second)]
    assert panel.get(f"/{first}").status_code == 404


def test_a_child_shows_the_guardian(panel: Panel, make_student: Any) -> None:  # noqa: F811
    guardian, child = _id(make_student().email), _id(make_student().email)
    name = f"kid{uuid4().hex[:8]}"
    _set(child, email=None, username=name, guardian_id=guardian)
    [row] = panel.get(q=name).json()
    assert row["email"] is None and row["username"] == name
    assert row["guardian_id"] == str(guardian) and "@" in row["guardian_email"]
    assert panel.get(f"/{guardian}").json()["children"][0]["id"] == str(child)
    # Neither can be staff: one isn't their own account, the other answers for a child.
    assert panel.do(child, "role", role="instructor").json()["reason"] == "not_own_account"
    assert panel.do(guardian, "role", role="instructor").json()["reason"] == "has_children"


def test_one_page_shows_what_the_person_has(panel: Panel, make_student: Any) -> None:  # noqa: F811
    student = make_student()
    group, _ = _group()
    order = _paid(student.client, group)
    page = panel.get(f"/{_id(student.email)}").json()
    assert (page["email"], page["state"], page["devices"]) == (student.email, "active", 1)
    [place] = page["places"]
    assert (place["item_id"], place["status"], place["source"]) == (str(group), "active", "paid")
    assert place["group_en"] and place["course_title_ar"]
    assert [o["id"] for o in page["orders"]] == [order["id"]]
    assert page["orders"][0]["paid_by_other"] is False and page["teaches"] == []


def test_suspending_ends_sessions_and_restoring_brings_it_back(
    panel: Panel,
    make_student: Any,  # noqa: F811
) -> None:
    student = make_student()
    user_id = _id(student.email)
    # A reason is required.
    assert panel.do(user_id, "suspend", reason="   ").status_code == 422
    for _ in range(2):
        assert panel.do(user_id, "suspend", reason="Shares the account").status_code == 204
    # The open session can't be renewed, and signing in is refused.
    assert student.client.post("/auth/refresh").status_code == 401
    assert _login(student.client, student.email).json()["code"] == "account_disabled"
    page = panel.get(f"/{user_id}").json()
    assert (page["state"], page["devices"]) == ("suspended", 0)
    # Suspended twice, written once, with the reason.
    [change] = page["changes"]
    assert (change["action"], change["after"]["reason"]) == ("user.suspend", "Shares the account")

    assert panel.do(user_id, "restore").status_code == 204
    assert _login(student.client, student.email).status_code == 200
    assert panel.get(f"/{user_id}").json()["state"] == "active"


def test_signing_out_every_device(panel: Panel, make_student: Any) -> None:  # noqa: F811
    student = make_student()
    user_id = _id(student.email)
    assert panel.do(user_id, "sign-out").status_code == 204
    query = select(RefreshToken).where(
        RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)
    )
    assert _db(lambda s: s.scalar(query)) is None
    assert panel.get(f"/{user_id}").json()["state"] == "active"


def test_an_instructor_and_back(panel: Panel, make_student: Any) -> None:  # noqa: F811
    user_id = _id(make_student().email)
    assert panel.do(user_id, "role", role="instructor").status_code == 204
    page = panel.get(f"/{user_id}").json()
    assert (page["role"], page["devices"]) == ("instructor", 0)

    # Not while they teach a group.
    group, _ = _group()
    assert (
        panel.client.post(
            f"/admin/cohorts/{group}/instructors",
            json={"email": page["email"]},
            headers=panel.headers,
        ).status_code
        == 201
    )
    assert panel.get(f"/{user_id}").json()["teaches"][0]["item_id"] == str(group)
    assert panel.do(user_id, "role", role="student").json()["reason"] == "teaches_groups"
    _db(lambda s: s.execute(CohortInstructor.__table__.delete()))
    assert panel.do(user_id, "role", role="student").status_code == 204
    assert [c["action"] for c in panel.get(f"/{user_id}").json()["changes"]] == ["user.role"] * 2


def test_nobody_touches_admins_or_makes_them(panel: Panel, make_student: Any) -> None:  # noqa: F811
    user_id = _id(make_student().email)
    assert panel.do(user_id, "role", role="admin").status_code == 422
    _set(user_id, email_verified_at=None)
    assert panel.do(user_id, "role", role="instructor").json()["reason"] == "unconfirmed_account"
    _set(user_id, role="admin")
    for action, body in (
        ("suspend", {"reason": "nope"}),
        ("restore", {}),
        ("sign-out", {}),
        ("role", {"role": "student"}),
    ):
        assert panel.do(user_id, action, **body).json()["code"] == "admin_account"
    assert panel.do(uuid4(), "sign-out").status_code == 404


def test_only_admins(make_student: Any) -> None:  # noqa: F811
    student = make_student()
    user_id = _id(student.email)
    assert student.client.get("/admin/people").status_code == 403
    assert student.client.get(f"/admin/people/{user_id}").status_code == 403
    assert (
        student.client.put(f"/admin/people/{user_id}/role", json={"role": "instructor"}).status_code
        == 403
    )
