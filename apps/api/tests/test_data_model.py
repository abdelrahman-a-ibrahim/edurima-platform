"""Database-level guarantees of the core data model (#72-#75).

These rules are enforced by PostgreSQL itself (constraints and unique indexes),
so they hold even if application code has a bug or requests race each other.
"""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.modules.auth.models import User
from edurima.modules.billing.models import Coupon, Order
from edurima.modules.catalog.models import Course
from edurima.modules.cohorts.models import Cohort
from edurima.modules.learning.models import Enrollment
from edurima.seed import seed
from tests.conftest import make_tenant, requires_db

pytestmark = requires_db


async def _user(session: AsyncSession, tenant: UUID, email: str = "a@x.com") -> User:
    user = User(tenant_id=tenant, email=email, full_name="A", password_hash="h")
    session.add(user)
    await session.flush()
    return user


async def _cohort(session: AsyncSession, tenant: UUID, seats: int = 2) -> Cohort:
    course = Course(tenant_id=tenant, slug="k8s", title_en="K", title_ar="ك")
    session.add(course)
    await session.flush()
    cohort = Cohort(
        tenant_id=tenant,
        course_id=course.id,
        slug="k8s-1",
        name_en="C",
        name_ar="د",
        starts_on=date(2027, 1, 24),
        seat_limit=seats,
    )
    session.add(cohort)
    await session.flush()
    return cohort


async def test_email_is_unique_per_tenant_case_insensitive(db_session: AsyncSession) -> None:
    tenant = await make_tenant(db_session)
    await _user(db_session, tenant, "Ahmed@Mail.com")
    # The same address with different capitalisation is rejected...
    with pytest.raises(IntegrityError):
        await _user(db_session, tenant, "ahmed@mail.com")


async def test_same_email_allowed_in_another_tenant(db_session: AsyncSession) -> None:
    # ...but another academy may have its own account with that email.
    await _user(db_session, await make_tenant(db_session), "same@mail.com")
    await _user(db_session, await make_tenant(db_session), "same@mail.com")


async def test_database_refuses_overbooking(db_session: AsyncSession) -> None:
    cohort = await _cohort(db_session, await make_tenant(db_session), seats=2)
    cohort.seats_taken = 3
    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_enrollment_needs_exactly_one_target(db_session: AsyncSession) -> None:
    tenant = await make_tenant(db_session)
    user = await _user(db_session, tenant)
    db_session.add(Enrollment(tenant_id=tenant, user_id=user.id))  # no cohort, no course
    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_one_active_enrollment_per_cohort(db_session: AsyncSession) -> None:
    tenant = await make_tenant(db_session)
    user = await _user(db_session, tenant)
    cohort = await _cohort(db_session, tenant)
    db_session.add(Enrollment(tenant_id=tenant, user_id=user.id, cohort_id=cohort.id))
    await db_session.flush()
    db_session.add(Enrollment(tenant_id=tenant, user_id=user.id, cohort_id=cohort.id))
    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_order_amounts_must_add_up(db_session: AsyncSession) -> None:
    tenant = await make_tenant(db_session)
    user = await _user(db_session, tenant)
    db_session.add(
        Order(
            tenant_id=tenant,
            user_id=user.id,
            item_type="cohort",
            item_id=user.id,
            currency="EGP",
            subtotal_minor=1000,
            discount_minor=100,
            amount_minor=500,
            provider="instapay",
            idempotency_key="k1",
            expires_at=datetime.now(UTC) + timedelta(minutes=15),
        )
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_provider_reference_maps_to_one_order(db_session: AsyncSession) -> None:
    tenant = await make_tenant(db_session)
    user = await _user(db_session, tenant)

    def order(key: str) -> Order:
        return Order(
            tenant_id=tenant,
            user_id=user.id,
            item_type="cohort",
            item_id=user.id,
            currency="EGP",
            subtotal_minor=1000,
            discount_minor=0,
            amount_minor=1000,
            provider="paymob",
            provider_ref="PM-123",
            idempotency_key=key,
        )

    db_session.add(order("k1"))
    await db_session.flush()
    # A second order claiming the same Paymob reference is rejected (webhook dedupe).
    db_session.add(order("k2"))
    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_percent_coupon_bounds(db_session: AsyncSession) -> None:
    tenant = await make_tenant(db_session)
    db_session.add(Coupon(tenant_id=tenant, code="EARLY", kind="percent", value=150))
    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_seed_is_idempotent(db_session: AsyncSession) -> None:
    # Running the seed twice in the same database creates everything only once.
    first = await seed(db_session, "admin-test@edurima.local", "a-strong-test-password")
    second = await seed(db_session, "admin-test@edurima.local", "a-strong-test-password")
    assert not second.admin_created and not second.course_created
    admins = await db_session.scalar(
        select(func.count()).select_from(User).where(User.email == "admin-test@edurima.local")
    )
    assert admins == 1
    assert first.admin_password is None  # a password was provided, none generated
