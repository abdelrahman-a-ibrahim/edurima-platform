"""Courses for ages 9 to 17: public catalog and admin endpoints (#370).

They live here and not in ``catalog`` because the pages show open groups, and
the admin rules depend on how many groups a course has (like series, #325).
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import NotFoundError
from edurima.modules.admin.service import changed
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import Principal, require_role
from edurima.modules.catalog import young
from edurima.modules.catalog.young import YoungCourse
from edurima.modules.cohorts import admin, service
from edurima.modules.cohorts.router import cohort_summary
from edurima.modules.cohorts.schemas import Money
from edurima.modules.cohorts.young_schemas import (
    AdminYoungOut,
    UnitBody,
    UnitsIn,
    YoungCourseDetailOut,
    YoungCourseOut,
    YoungProfileBody,
)
from edurima.modules.learning.lessons import has_prices, lesson_counts
from edurima.modules.learning.outline import list_outline

router = APIRouter(prefix="/catalog/young-courses", tags=["catalog"])
admin_router = APIRouter(prefix="/admin/courses", tags=["admin"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]

# Far more groups than the courses on sale have at one time.
MAX_GROUPS = 500


# --- Public ----------------------------------------------------------------------------------
def _page(
    item: YoungCourse, cohorts: list[service.CohortInfo], has_lessons: bool
) -> YoungCourseDetailOut:
    """One course with its groups in starting order."""
    course = item.course
    groups = [cohort_summary(c, course, None) for c in sorted(cohorts, key=lambda c: c.starts_on)]
    # A group can have its own price, so show the cheapest one that is open.
    open_ids = {c.id for c in cohorts if c.bookable}
    cheapest = min(
        (g for g in groups if g.id in open_ids), key=lambda g: g.price.egp_minor, default=None
    )
    recorded = course.kind == "recorded"
    return YoungCourseDetailOut(
        id=course.id,
        slug=course.slug,
        kind=course.kind,
        subject=item.subject,  # type: ignore[arg-type]  # checked by the database
        age_min=item.age_min,
        age_max=item.age_max,
        secondary=item.secondary,
        title_en=course.title_en,
        title_ar=course.title_ar,
        summary_en=course.summary_en,
        summary_ar=course.summary_ar,
        teaching_language=course.teaching_language,
        unit_count=len(item.units),
        price=cheapest.price
        if cheapest
        else Money(egp_minor=course.price_egp_minor, usd_minor=course.price_usd_minor),
        early=cheapest.early if cheapest else None,
        available=has_lessons and has_prices(course) if recorded else bool(open_ids),
        description_en=course.description_en,
        description_ar=course.description_ar,
        needs_en=item.needs_en,
        needs_ar=item.needs_ar,
        project_en=item.project_en,
        project_ar=item.project_ar,
        units=[UnitBody.model_validate(unit, from_attributes=True) for unit in item.units],
        groups=[] if recorded else groups,
    )


async def _pages(
    session: AsyncSession, items: list[YoungCourse] | None = None
) -> list[YoungCourseDetailOut]:
    """``items`` (or every published course) with their groups; a few dozen at most."""
    if items is None:
        items = await young.list_young(session)
    ids = {item.course.id for item in items}
    if not ids:
        return []
    lessons = await lesson_counts(session, ids)
    groups: dict[UUID, list[service.CohortInfo]] = {}
    for cohort in await service.list_listed_cohorts(
        session, limit=MAX_GROUPS, after_id=None, course_ids=ids
    ):
        groups.setdefault(cohort.course_id, []).append(cohort)
    return [
        _page(item, groups.get(item.course.id, []), item.course.id in lessons) for item in items
    ]


@router.get("")
async def list_young_courses(session: ReadSession) -> list[YoungCourseOut]:
    """Courses for ages 9 to 17; the page groups them by age and subject."""
    fields = set(YoungCourseOut.model_fields)
    return [YoungCourseOut(**p.model_dump(include=fields)) for p in await _pages(session)]


@router.get("/{slug}")
async def get_young_course(slug: str, session: ReadSession) -> YoungCourseDetailOut:
    """One course with its curriculum, and its groups or recorded lessons."""
    item = next((i for i in await young.list_young(session) if i.course.slug == slug), None)
    if item is None:
        raise NotFoundError("Course not found.")
    [page] = await _pages(session, [item])
    if item.course.kind == "recorded":
        page.lessons = await list_outline(session, item.course)
    return page


# --- Admin -----------------------------------------------------------------------------------
async def _state(session: AsyncSession, course_id: UUID) -> AdminYoungOut:
    """The profile and the curriculum as they are now."""
    units = await young.list_units(session, course_id)
    item = await young.get_young(session, course_id)
    return AdminYoungOut(
        profile=YoungProfileBody.model_validate(
            {field: getattr(item, field) for field in young.PROFILE_FIELDS}
        )
        if item
        else None,
        units=[UnitBody.model_validate(unit, from_attributes=True) for unit in units],
    )


def _for_audit(state: AdminYoungOut) -> dict[str, Any]:
    """The profile, and the unit titles only: whole texts would fill the log."""
    profile = state.profile.model_dump() if state.profile else {}
    return {
        "audience": "young" if state.profile else "adult",
        **profile,
        "units": [unit.title_en for unit in state.units],
    }


async def _audit_change(
    session: AsyncSession,
    request: Request,
    admin_user: Principal,
    course_id: UUID,
    old: AdminYoungOut,
) -> AdminYoungOut:
    """Write what changed to the audit log; returns the new state."""
    new = await _state(session, course_id)
    before, after = changed(_for_audit(old), _for_audit(new))
    if after or before:
        await audit(
            session,
            request,
            admin_user,
            action="course.update",
            target_type="course",
            target_id=course_id,
            before=before,
            after=after,
        )
    return new


@admin_router.get("/{course_id}/young")
async def admin_get_young(course_id: UUID, _: AdminUser, session: ReadSession) -> AdminYoungOut:
    """The course's age profile, if any, and its curriculum."""
    return await _state(session, course_id)


@admin_router.put("/{course_id}/young")
async def admin_save_young(
    course_id: UUID,
    body: YoungProfileBody,
    request: Request,
    admin_user: AdminUser,
    session: WriteSession,
) -> AdminYoungOut:
    """Sell the course in Edurima NextGen, or change its profile. Audited."""
    old = await _state(session, course_id)
    count = (await admin.cohort_counts(session)).get(course_id, 0)
    await young.save_profile(session, course_id, body.model_dump(), cohort_count=count)
    return await _audit_change(session, request, admin_user, course_id, old)


@admin_router.delete("/{course_id}/young", status_code=status.HTTP_204_NO_CONTENT)
async def admin_drop_young(
    course_id: UUID, request: Request, admin_user: AdminUser, session: WriteSession
) -> None:
    """Move the course back to the adults' catalog, as a draft. Audited."""
    old = await _state(session, course_id)
    count = (await admin.cohort_counts(session)).get(course_id, 0)
    await young.drop_profile(session, course_id, cohort_count=count)
    await _audit_change(session, request, admin_user, course_id, old)


@admin_router.put("/{course_id}/units")
async def admin_save_units(
    course_id: UUID,
    body: UnitsIn,
    request: Request,
    admin_user: AdminUser,
    session: WriteSession,
) -> AdminYoungOut:
    """Replace the course's curriculum. Audited by unit titles."""
    old = await _state(session, course_id)
    await young.save_units(session, course_id, [u.model_dump() for u in body.units])
    return await _audit_change(session, request, admin_user, course_id, old)
