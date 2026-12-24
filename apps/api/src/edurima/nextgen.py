"""Load the first courses of Edurima NextGen as drafts (#372).

Creates each course of ``nextgen_content`` that isn't there yet, with its age
profile and curriculum. A course that exists is left alone, whatever changed in
it, so running this again never undoes the owner's work. Courses start as drafts
without a price: the owner reads them, sets the price and publishes them in the
admin panel.

It also adds a first exercise (``nextgen_exercises``), as a draft, to each of
these courses that has no exercise at all (#376).

Usage:
    uv run python -m edurima.nextgen
"""

import asyncio
from collections import Counter

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import DEFAULT_TENANT_ID, get_settings
from edurima.core.db.session import create_database
from edurima.core.tenancy import current_tenant, reset_current_tenant, set_current_tenant
from edurima.models import import_all_models
from edurima.modules.catalog import admin, young
from edurima.modules.catalog.models import Course
from edurima.modules.exercises.admin import list_exercises, save_exercise
from edurima.nextgen_content import COURSES
from edurima.nextgen_exercises import EXERCISES


async def load(session: AsyncSession) -> list[str]:
    """Create the missing courses for the current tenant; returns their addresses."""
    existing = set(
        await session.scalars(select(Course.slug).where(Course.tenant_id == current_tenant()))
    )
    created = []
    # Each subject keeps its own order: the list of courses is from young to old.
    places: Counter[str] = Counter()
    for item in COURSES:
        places[item.subject] += 1
        if item.slug in existing:
            continue
        course = await admin.create_course(
            session,
            {
                "slug": item.slug,
                "kind": "live",
                "teaching_language": "ar",
                "title_en": item.title.en,
                "title_ar": item.title.ar,
                "summary_en": item.summary.en,
                "summary_ar": item.summary.ar,
                "description_en": item.description.en,
                "description_ar": item.description.ar,
                "price_egp_minor": 0,
                "price_usd_minor": 0,
            },
        )
        await young.save_profile(
            session,
            course.id,
            {
                "subject": item.subject,
                "age_min": item.age_min,
                "age_max": item.age_max,
                "secondary": item.secondary,
                "position": places[item.subject] * 10,
                "needs_en": item.needs.en,
                "needs_ar": item.needs.ar,
                "project_en": item.project.en,
                "project_ar": item.project.ar,
            },
            cohort_count=0,
        )
        await young.save_units(
            session,
            course.id,
            [
                {
                    "title_en": title.en,
                    "title_ar": title.ar,
                    "body_en": body.en,
                    "body_ar": body.ar,
                }
                for title, body in item.units
            ],
        )
        created.append(item.slug)
    return created


async def load_exercises(session: AsyncSession) -> list[str]:
    """Add the first exercise where a course has none; returns the courses' addresses."""
    rows = await session.execute(
        select(Course.slug, Course.id).where(
            Course.tenant_id == current_tenant(), Course.slug.in_(EXERCISES)
        )
    )
    created = []
    for slug, course_id in rows.all():
        if await list_exercises(session, course_id):
            continue
        title, questions = EXERCISES[slug]
        await save_exercise(
            session,
            course_id,
            {
                "title_en": title.en,
                "title_ar": title.ar,
                "lesson_id": None,
                "after_lecture": 1,
                "max_tries": 3,
                "published": False,
            },
            list(questions),
        )
        created.append(slug)
    return created


async def _main() -> None:
    """Run against ``DATABASE_URL`` and commit."""
    # Foreign keys point at tables of other modules, so all of them must be known.
    import_all_models()
    db = create_database(get_settings())
    token = set_current_tenant(DEFAULT_TENANT_ID)
    try:
        async with db.write_factory() as session, session.begin():
            created = await load(session)
            exercises = await load_exercises(session)
    finally:
        reset_current_tenant(token)
        await db.dispose()
    print(f"draft courses created: {', '.join(created) or 'none, all exist already'}")
    print(f"draft exercises added to: {', '.join(exercises) or 'none'}")


if __name__ == "__main__":
    asyncio.run(_main())
