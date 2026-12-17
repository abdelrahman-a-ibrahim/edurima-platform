"""Prepare a database for the browser end-to-end tests (#123).

Creates, or brings back to a known state:

- the tenant and an admin account (through ``edurima.seed``), with two-step
  sign-in turned off so the test can set it up and learn the secret;
- a published live course ``e2e-live-course`` with one open cohort whose only
  lecture starts two hours from now, so booking is still open (it closes one
  hour before) and, with ``JOIN_OPENS_MINUTES_BEFORE=180``, the Join button is
  already enabled for enrolled students.

Earlier e2e cohorts are marked completed, so each run books a fresh one.
Refuses to run in production.

    E2E_ADMIN_EMAIL=... SEED_ADMIN_PASSWORD=... uv run python scripts/e2e_seed.py
"""

import asyncio
import os
import secrets
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import DEFAULT_TENANT_ID, get_settings
from edurima.core.db.session import create_database
from edurima.core.tenancy import reset_current_tenant, set_current_tenant
from edurima.models import import_all_models
from edurima.modules.auth import service as auth_service
from edurima.modules.catalog.models import Course
from edurima.modules.cohorts.models import Cohort, CohortSession
from edurima.seed import seed

COURSE_SLUG = "e2e-live-course"
# 1,500 EGP: a realistic paid price, so the money path is exercised.
PRICE_EGP_MINOR = 150_000


async def _course(session: AsyncSession) -> Course:
    """The published e2e course, created on first use."""
    course = await session.scalar(
        select(Course).where(Course.tenant_id == DEFAULT_TENANT_ID, Course.slug == COURSE_SLUG)
    )
    if course is None:
        course = Course(
            tenant_id=DEFAULT_TENANT_ID,
            slug=COURSE_SLUG,
            kind="live",
            status="published",
            title_en="E2E live course",
            title_ar="E2E live course",
            summary_en="Created by the end-to-end tests.",
            summary_ar="أنشأتها اختبارات المسار الكامل.",
            teaching_language="ar",
            price_egp_minor=PRICE_EGP_MINOR,
            price_usd_minor=5_000,
        )
        session.add(course)
        await session.flush()
    return course


async def _fresh_cohort(session: AsyncSession, course: Course) -> Cohort:
    """Close earlier e2e cohorts and open a new one with a lecture in two hours."""
    # Only one bookable cohort at a time, so the course page is unambiguous.
    await session.execute(
        update(Cohort)
        .where(Cohort.course_id == course.id, Cohort.status == "open")
        .values(status="completed")
    )
    starts_at = (datetime.now(UTC) + timedelta(hours=2)).replace(microsecond=0)
    stamp = starts_at.strftime("%Y%m%d%H%M%S")
    cohort = Cohort(
        tenant_id=DEFAULT_TENANT_ID,
        course_id=course.id,
        slug=f"e2e-{stamp}",
        name_en=f"E2E group {stamp}",
        name_ar=f"مجموعة E2E {stamp}",
        status="open",
        starts_on=starts_at.date(),
        seat_limit=30,
        price_egp_minor=PRICE_EGP_MINOR,
        price_usd_minor=5_000,
    )
    session.add(cohort)
    await session.flush()
    session.add(
        CohortSession(
            tenant_id=DEFAULT_TENANT_ID,
            cohort_id=cohort.id,
            position=1,
            title_en="Why Kubernetes",
            title_ar="Why Kubernetes",
            starts_at=starts_at,
            duration_minutes=120,
            room_name=f"edurima-{secrets.token_urlsafe(16)}",
        )
    )
    return cohort


async def main() -> int:
    """Seed and print the cohort slug; returns the process exit code."""
    settings = get_settings()
    # Never touch a production database.
    if settings.is_production:
        print("Refusing to run the e2e seed in production.", file=sys.stderr)
        return 1
    email = os.environ["E2E_ADMIN_EMAIL"]
    password = os.environ["SEED_ADMIN_PASSWORD"]
    import_all_models()
    database = create_database(settings)
    token = set_current_tenant(DEFAULT_TENANT_ID)
    try:
        # One transaction for the whole seed.
        async with database.write_factory() as session, session.begin():
            await seed(session, email, password)
            await session.flush()
            # The test sets up two-step sign-in itself, so start without it.
            await auth_service.mfa_reset(session, email)
            cohort = await _fresh_cohort(session, await _course(session))
    finally:
        reset_current_tenant(token)
        await database.dispose()
    print(f"e2e course {COURSE_SLUG}, cohort {cohort.slug}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
