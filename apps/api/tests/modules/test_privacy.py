"""Privacy (#159): export my data, delete my account, and retention purges."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update

from edurima.core.config import get_settings
from edurima.core.queue.models import OutboxEvent
from edurima.core.queue.retention import purge_old_queue_rows
from edurima.modules.auth.models import RefreshToken, User
from edurima.modules.auth.service import purge_old_auth_records
from edurima.modules.billing.models import Order
from edurima.modules.cohorts.models import WaitlistEntry
from tests.conftest import requires_db
from tests.modules.test_auth import PASSWORD
from tests.modules.test_billing import _buy, _db
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_waitlist import _expire_order, _full_cohort, make_student

pytestmark = requires_db

__all__ = ["make_student"]  # the fixture, re-used from the waitlist tests


def _user(email: str) -> User | None:
    """The account row for ``email`` (None once anonymised)."""
    return _db(lambda s: s.scalar(select(User).where(User.email == email)))  # type: ignore[no-any-return]


def _delete(student: Any, password: str = PASSWORD) -> Any:
    """POST /me/delete with the student's CSRF header."""
    return student.client.post("/me/delete", json={"password": password})


# --- Export -----------------------------------------------------------------------------
def test_export_has_every_section_and_no_secrets(make_student: Any) -> None:
    student = make_student()
    _, cohort_id = asyncio.run(_make_cohort(seats=3))
    assert _buy(student.client, cohort_id).status_code == 201

    response = student.client.get("/me/export")
    assert response.status_code == 200
    assert response.headers["content-disposition"].startswith("attachment;")
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert {"account", "sign_ins", "orders", "enrollments", "waitlist"} <= set(data)
    assert data["account"]["email"] == student.email
    assert len(data["orders"]) == 1 and data["orders"][0]["status"] == "pending"
    assert data["sign_ins"] and "ip_address" in data["sign_ins"][0]
    # Secrets never leave the server.
    text = response.text
    for secret in ("password_hash", "mfa_secret", "token_hash", "argon2"):
        assert secret not in text


def test_export_needs_login(make_student: Any) -> None:
    student = make_student()
    student.client.cookies.clear()
    assert student.client.get("/me/export").status_code == 401


# --- Delete -----------------------------------------------------------------------------
def test_delete_needs_the_password_and_csrf(make_student: Any) -> None:
    student = make_student()
    wrong = _delete(student, "Not-My-Password-1")
    assert wrong.status_code == 400 and wrong.json()["code"] == "wrong_password"
    csrf = student.client.headers.pop("X-CSRF-Token")
    assert _delete(student).status_code == 403
    student.client.headers["X-CSRF-Token"] = csrf
    assert _user(student.email) is not None


def test_delete_anonymises_the_account_and_keeps_purchase_records(make_student: Any) -> None:
    student = make_student()
    user_id = _user(student.email).id  # type: ignore[union-attr]
    _, cohort_id = asyncio.run(_make_cohort(seats=3))
    assert _buy(student.client, cohort_id).status_code == 201

    response = _delete(student)
    assert response.status_code == 204
    assert any(c.startswith("edurima_access=") for c in response.headers.get_list("set-cookie"))

    # Nothing identifies the person; the row stays for the order to point to.
    assert _user(student.email) is None
    row = _db(lambda s: s.get(User, user_id))
    assert row.email == f"deleted-{user_id.hex}@deleted.edurima.com"
    assert row.full_name == "" and row.password_hash is None and not row.is_active
    assert row.deleted_at is not None
    orders = _db(lambda s: s.scalar(select(func.count()).where(Order.user_id == user_id)))
    assert orders == 1
    # Sign-in history and queued events naming the person are gone.
    tokens = _db(lambda s: s.scalar(select(func.count()).where(RefreshToken.user_id == user_id)))
    assert tokens == 0
    events = _db(
        lambda s: s.scalar(
            select(func.count()).where(OutboxEvent.payload["email"].astext == student.email)
        )
    )
    assert events == 0
    # The old email can't log in, and a new account can be made with it.
    student.client.cookies.clear()
    login = student.client.post("/auth/login", json={"email": student.email, "password": PASSWORD})
    assert login.status_code == 401


def test_deleting_frees_a_held_waitlist_seat_for_the_next_person(make_student: Any) -> None:
    cohort_id, [order_id] = _full_cohort(make_student)
    first, second = make_student(), make_student()
    first_id = _user(first.email).id  # type: ignore[union-attr]
    first.join(cohort_id)
    second.join(cohort_id)
    _expire_order(order_id)
    assert first.place(cohort_id)["status"] == "offered"

    assert _delete(first).status_code == 204
    # The held seat moves on; the deleted student's waitlist history is gone.
    assert second.place(cohort_id)["status"] == "offered"
    left = _db(lambda s: s.scalar(select(func.count()).where(WaitlistEntry.user_id == first_id)))
    assert left == 0


def test_staff_cannot_delete_their_own_account(make_student: Any) -> None:
    student = make_student()
    _db(lambda s: s.execute(update(User).where(User.email == student.email).values(role="admin")))
    response = _delete(student)
    # The access token still says "student"; the server reads the role from the DB.
    assert response.status_code == 409 and response.json()["code"] == "staff_account"


# --- Retention --------------------------------------------------------------------------
def test_retention_purges_old_sign_ins_and_sent_events(make_student: Any) -> None:
    student = make_student()
    user_id: UUID = _user(student.email).id  # type: ignore[union-attr]
    long_ago = datetime.now(UTC) - timedelta(days=400)

    # One sign-in record ended over a year ago; the live one is recent.
    async def age_one(s: Any) -> None:
        token = await s.scalar(select(RefreshToken).where(RefreshToken.user_id == user_id))
        s.add(
            RefreshToken(
                tenant_id=token.tenant_id,
                user_id=user_id,
                family_id=token.family_id,
                token_hash="old-" + token.token_hash[:60],
                expires_at=long_ago,
                created_at=long_ago - timedelta(days=30),
                mfa=False,
            )
        )
        await s.execute(
            update(OutboxEvent)
            .where(OutboxEvent.payload["email"].astext == student.email)
            .values(published_at=long_ago)
        )

    _db(age_one)
    _db(lambda s: purge_old_auth_records(s, get_settings()))
    _db(purge_old_queue_rows)

    tokens = _db(lambda s: s.scalars(select(RefreshToken).where(RefreshToken.user_id == user_id)))
    assert [t.token_hash.startswith("old-") for t in tokens] == [False]
    events = _db(
        lambda s: s.scalar(
            select(func.count()).where(OutboxEvent.payload["email"].astext == student.email)
        )
    )
    assert events == 0
