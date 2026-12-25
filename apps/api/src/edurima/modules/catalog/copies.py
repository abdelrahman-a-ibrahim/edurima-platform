"""The recorded version of a live course (#403).

A course is live or recorded, never both: they have their own price, students
and place in the catalog. This makes the second one from the first, so the admin
only adds the lessons. The copy is a draft, and changing one later doesn't
change the other.
"""

from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError
from edurima.core.tenancy import current_tenant
from edurima.modules.catalog import young
from edurima.modules.catalog.admin import create_course, get_course_row
from edurima.modules.catalog.models import Course

COPIED = (
    "summary_en",
    "summary_ar",
    "description_en",
    "description_ar",
    "teaching_language",
    "app_only",
    # Starts at the live price, so publishing too early never gives it away.
    "price_egp_minor",
    "price_usd_minor",
)
# Course columns are this long, and the endings below must fit.
SLUG_MAX = 80
TITLE_MAX = 160
SLUG_END = "-recorded"
TITLE_END_EN = " (recorded)"
TITLE_END_AR = " (مسجّلة)"


def _with_ending(text: str, ending: str, longest: int) -> str:
    """``text`` with the ending, cut so both fit."""
    return text[: longest - len(ending)].rstrip(" -") + ending


async def make_recorded(session: AsyncSession, course_id: UUID) -> Course:
    """Create the recorded version of a live course: texts, age profile and curriculum.

    Raises:
        NotFoundError: Unknown course.
        ConflictError: It isn't a live course (``not_live``), or it has a
            recorded version already (``copy_exists``).
    """
    live = await get_course_row(session, course_id)
    if live.kind == "recorded":
        raise ConflictError("This course is already recorded.", reason="not_live")
    slug = _with_ending(live.slug, SLUG_END, SLUG_MAX)
    # A second click would leave two half-filled courses to clean up.
    if await session.scalar(
        select(exists().where(Course.tenant_id == current_tenant(), Course.slug == slug))
    ):
        raise ConflictError("It has a recorded version already.", reason="copy_exists")
    copy = await create_course(
        session,
        {
            **{name: getattr(live, name) for name in COPIED},
            "slug": slug,
            "kind": "recorded",
            "status": "draft",
            "title_en": _with_ending(live.title_en, TITLE_END_EN, TITLE_MAX),
            "title_ar": _with_ending(live.title_ar, TITLE_END_AR, TITLE_MAX),
        },
    )
    # The curriculum helps adults' courses too; the age profile makes it a NextGen course.
    units = await young.list_units(session, live.id)
    await young.save_units(
        session, copy.id, [{f: getattr(u, f) for f in young.UNIT_FIELDS} for u in units]
    )
    if profile := await young.get_young(session, live.id):
        await young.save_profile(
            session,
            copy.id,
            {f: getattr(profile, f) for f in young.PROFILE_FIELDS},
            cohort_count=0,
        )
    return copy
