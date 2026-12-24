"""Development and staging seed data (#75).

Creates, if missing: the Edurima tenant, an admin user and the first Kubernetes
course with a draft cohort of six live sessions. Safe to run any number of times
(every record is looked up before it is created).

Usage:
    uv run python -m edurima.seed

The admin password comes from ``SEED_ADMIN_PASSWORD``; if unset, a random one
is generated and printed once. Never run with real student data in mind: the
real cohort schedule and prices are set in the admin panel (#26, #113).
"""

import asyncio
import os
import secrets
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import DEFAULT_TENANT_ID, get_settings
from edurima.core.db.session import create_database
from edurima.core.tenancy import reset_current_tenant, set_current_tenant
from edurima.core.tenants.models import Tenant
from edurima.modules.auth.models import User
from edurima.modules.auth.passwords import hash_password
from edurima.modules.catalog.models import Course
from edurima.modules.cohorts.models import Cohort, CohortSession
from edurima.modules.community.spaces import create_default_spaces

# The six sessions of the first cohort, from the "Kubernetes with Abdelrahman" series.
# Technical titles stay in English in both languages (owner decision, 2026-12-15).
SESSIONS = [
    "Why Kubernetes",
    "Kubernetes architecture",
    "Workloads and resources",
    "Networking and storage",
    "Cluster operations",
    "Production practices",
]


@dataclass
class SeedResult:
    """What the seed created (False = it already existed)."""

    tenant_created: bool
    admin_created: bool
    course_created: bool
    admin_password: str | None = None


async def seed(session: AsyncSession, admin_email: str, admin_password: str | None) -> SeedResult:
    """Insert seed data into ``session`` (flushes; the caller commits).

    Args:
        session: An open session; the caller controls the transaction.
        admin_email: Email of the admin account to ensure.
        admin_password: Admin password; a random one is generated when None.

    Returns:
        A ``SeedResult`` describing what was created.
    """
    # 1. Tenant #1: Edurima itself.
    tenant = await session.get(Tenant, DEFAULT_TENANT_ID)
    tenant_created = tenant is None
    if tenant is None:
        tenant = Tenant(
            id=DEFAULT_TENANT_ID,
            name="Edurima",
            slug="edurima",
            primary_domain="www.edurima.com",
            default_locale="ar",
            default_currency="EGP",
            branding={},
        )
        session.add(tenant)
        await session.flush()

    # 2. Admin user (looked up by email within the tenant).
    admin = await session.scalar(
        select(User).where(User.tenant_id == tenant.id, User.email == admin_email)
    )
    admin_created = admin is None
    generated: str | None = None
    if admin is None:
        password = admin_password or (generated := secrets.token_urlsafe(18))
        session.add(
            User(
                tenant_id=tenant.id,
                email=admin_email,
                password_hash=hash_password(password),
                full_name="Edurima Admin",
                role="admin",
                locale="en",
                email_verified_at=datetime.now(UTC),
            )
        )

    # 3. The Kubernetes course with a draft cohort and its six sessions.
    course = await session.scalar(
        select(Course).where(Course.tenant_id == tenant.id, Course.slug == "kubernetes")
    )
    course_created = course is None
    if course is None:
        course = Course(
            tenant_id=tenant.id,
            slug="kubernetes",
            kind="live",
            status="draft",
            title_en="Kubernetes from zero to production",
            title_ar="Kubernetes from zero to production",
            summary_en="Build, run and troubleshoot real Kubernetes clusters.",
            summary_ar="ابنِ Kubernetes clusters حقيقية وشغّلها وعالج مشاكلها.",
            teaching_language="ar",
            price_egp_minor=0,
            price_usd_minor=0,
        )
        session.add(course)
        await session.flush()

        # Placeholder schedule: weekly sessions; the real dates come from #26.
        first_session = datetime(2027, 1, 24, 18, 0, tzinfo=UTC)  # 20:00 Cairo
        cohort = Cohort(
            tenant_id=tenant.id,
            course_id=course.id,
            slug="kubernetes-jan-2027",
            name_en="Kubernetes, 24 January 2027 group",
            name_ar="Kubernetes، مجموعة 24 يناير 2027",
            status="draft",
            starts_on=date(2027, 1, 24),
            seat_limit=30,
        )
        session.add(cohort)
        await session.flush()
        for i, title in enumerate(SESSIONS, start=1):
            session.add(
                CohortSession(
                    tenant_id=tenant.id,
                    cohort_id=cohort.id,
                    position=i,
                    title_en=title,
                    title_ar=title,
                    starts_at=first_session + timedelta(weeks=i - 1),
                    duration_minutes=120,
                    # Unguessable room name, lower case like XMPP (#302); joining
                    # still requires a personal token.
                    room_name=f"edurima-{secrets.token_hex(16)}",
                )
            )

    # 4. The first community spaces (#356).
    token = set_current_tenant(tenant.id)
    try:
        await create_default_spaces(session)
    finally:
        reset_current_tenant(token)

    await session.flush()
    return SeedResult(tenant_created, admin_created, course_created, generated)


async def _main() -> None:
    """Run the seed against ``DATABASE_URL`` and commit."""
    db = create_database(get_settings())
    email = os.environ.get("SEED_ADMIN_EMAIL", "admin@edurima.local")
    # Every row belongs to Edurima itself, tenant number one.
    token = set_current_tenant(DEFAULT_TENANT_ID)
    try:
        async with db.write_factory() as session, session.begin():
            result = await seed(session, email, os.environ.get("SEED_ADMIN_PASSWORD"))
    finally:
        reset_current_tenant(token)
        await db.dispose()

    # Report what happened; print a generated password exactly once.
    print(f"tenant created: {result.tenant_created}")
    print(f"admin created: {result.admin_created} ({email})")
    if result.admin_password:
        print(f"generated admin password (store it now, it is not saved): {result.admin_password}")
    print(f"kubernetes course and cohort created: {result.course_created}")


if __name__ == "__main__":
    asyncio.run(_main())
