"""Admin endpoints for courses, cohorts and lectures (#113). Admin role only.

Writes clear the public catalog cache for the cohort, so its page shows the
change at once (other catalog pages refresh within ``CACHE_TTL_SECONDS``).
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import BadRequestError
from edurima.core.logging import get_logger
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.deps import Principal, require_role
from edurima.modules.catalog.service import CourseInfo, get_courses, list_courses
from edurima.modules.cohorts import admin
from edurima.modules.cohorts.admin_schemas import (
    AdminCohortDetailOut,
    AdminCohortIn,
    AdminCohortOut,
    AdminCohortPatch,
    AdminCourseOut,
    AdminSessionIn,
    AdminSessionOut,
    AdminSessionPatch,
)
from edurima.modules.cohorts.models import Cohort, CohortSession

router = APIRouter(prefix="/admin", tags=["admin"])
log = get_logger(__name__)
AdminUser = Annotated[Principal, Depends(require_role("admin"))]


def _cohort_out(c: Cohort, course: CourseInfo | None, session_count: int) -> AdminCohortOut:
    """One cohort row."""
    return AdminCohortOut(
        id=c.id,
        course_id=c.course_id,
        course_title_en=course.title_en if course else "",
        course_title_ar=course.title_ar if course else "",
        slug=c.slug,
        name_en=c.name_en,
        name_ar=c.name_ar,
        status=c.status,
        starts_on=c.starts_on,
        timezone=c.timezone,
        seat_limit=c.seat_limit,
        seats_taken=c.seats_taken,
        price_egp_minor=c.price_egp_minor,
        price_usd_minor=c.price_usd_minor,
        session_count=session_count,
    )


def _session_out(s: CohortSession) -> AdminSessionOut:
    """One lecture row."""
    return AdminSessionOut(
        id=s.id,
        position=s.position,
        title_en=s.title_en,
        title_ar=s.title_ar,
        starts_at=s.starts_at,
        duration_minutes=s.duration_minutes,
        status=s.status,
    )


async def _detail(session: AsyncSession, cohort: Cohort) -> AdminCohortDetailOut:
    """A cohort with its course titles and lectures."""
    course = (await get_courses(session, {cohort.course_id})).get(cohort.course_id)
    lectures = await admin.list_session_rows(session, cohort.id)
    row = _cohort_out(cohort, course, len(lectures))
    return AdminCohortDetailOut(**row.model_dump(), sessions=[_session_out(s) for s in lectures])


async def _forget_cached(request: Request, *slugs: str) -> None:
    """Drop cached catalog responses that show these cohorts (and the first list page)."""
    store = request.app.state.store
    tenant = current_tenant()
    for slug in slugs:
        await store.delete(f"cache:{tenant}:cohorts:detail:{slug}")
    await store.delete(f"cache:{tenant}:cohorts:list:50:")


async def _course(session: AsyncSession, course_id: UUID) -> CourseInfo:
    """The course a cohort belongs to (must exist in this tenant)."""
    course = (await get_courses(session, {course_id})).get(course_id)
    if course is None:
        raise BadRequestError("Unknown course.", reason="unknown_course")
    return course


# ------------------------------------------------------------------ Courses
@router.get("/courses")
async def admin_list_courses(admin_user: AdminUser, session: ReadSession) -> list[AdminCourseOut]:
    """Courses to choose from when creating a cohort."""
    return [
        AdminCourseOut(
            id=c.id,
            slug=c.slug,
            title_en=c.title_en,
            title_ar=c.title_ar,
            status=c.status,
            price_egp_minor=c.price_egp_minor,
            price_usd_minor=c.price_usd_minor,
        )
        for c in await list_courses(session)
    ]


# ------------------------------------------------------------------ Cohorts
@router.get("/cohorts")
async def admin_list_cohorts(admin_user: AdminUser, session: ReadSession) -> list[AdminCohortOut]:
    """Every cohort (drafts included), newest start first."""
    rows = await admin.list_cohort_rows(session)
    courses = await get_courses(session, {c.course_id for c, _ in rows})
    return [_cohort_out(c, courses.get(c.course_id), n) for c, n in rows]


@router.post("/cohorts", status_code=201)
async def admin_create_cohort(
    body: AdminCohortIn, admin_user: AdminUser, session: WriteSession
) -> AdminCohortDetailOut:
    """Create a draft cohort."""
    await _course(session, body.course_id)
    cohort = await admin.create_cohort(session, **body.model_dump())
    log.info("admin_cohort_created", admin_id=str(admin_user.user_id), cohort_id=str(cohort.id))
    return await _detail(session, cohort)


@router.get("/cohorts/{cohort_id}")
async def admin_get_cohort(
    cohort_id: UUID, admin_user: AdminUser, session: ReadSession
) -> AdminCohortDetailOut:
    """A cohort with its lectures."""
    return await _detail(session, await admin.get_cohort_row(session, cohort_id))


@router.patch("/cohorts/{cohort_id}")
async def admin_update_cohort(
    cohort_id: UUID,
    body: AdminCohortPatch,
    request: Request,
    admin_user: AdminUser,
    session: WriteSession,
) -> AdminCohortDetailOut:
    """Edit a cohort, or publish/close it via ``status``."""
    changes = body.model_dump(exclude_unset=True)
    before = await admin.get_cohort_row(session, cohort_id)
    old_slug = before.slug
    course = await _course(session, changes.get("course_id") or before.course_id)
    cohort = await admin.update_cohort(
        session, cohort_id, changes, course_price_egp_minor=course.price_egp_minor
    )
    await _forget_cached(request, old_slug, cohort.slug)
    log.info(
        "admin_cohort_updated",
        admin_id=str(admin_user.user_id),
        cohort_id=str(cohort_id),
        fields=sorted(changes),
    )
    return await _detail(session, cohort)


# ------------------------------------------------------------------ Lectures
@router.post("/cohorts/{cohort_id}/sessions", status_code=201)
async def admin_add_session(
    cohort_id: UUID,
    body: AdminSessionIn,
    request: Request,
    admin_user: AdminUser,
    session: WriteSession,
) -> AdminCohortDetailOut:
    """Add a lecture; returns the cohort with its renumbered lectures."""
    await admin.add_session(session, cohort_id, **body.model_dump())
    cohort = await admin.get_cohort_row(session, cohort_id)
    await _forget_cached(request, cohort.slug)
    return await _detail(session, cohort)


@router.patch("/sessions/{session_id}")
async def admin_update_session(
    session_id: UUID,
    body: AdminSessionPatch,
    request: Request,
    admin_user: AdminUser,
    session: WriteSession,
) -> AdminCohortDetailOut:
    """Edit or cancel an upcoming lecture."""
    lecture = await admin.update_session(session, session_id, body.model_dump(exclude_unset=True))
    cohort = await admin.get_cohort_row(session, lecture.cohort_id)
    await _forget_cached(request, cohort.slug)
    return await _detail(session, cohort)


@router.delete("/sessions/{session_id}")
async def admin_delete_session(
    session_id: UUID, request: Request, admin_user: AdminUser, session: WriteSession
) -> AdminCohortDetailOut:
    """Delete a lecture of a cohort nobody booked yet."""
    lecture_cohort = (await admin.get_cohort_row_for_session(session, session_id)).id
    await admin.delete_session(session, session_id)
    cohort = await admin.get_cohort_row(session, lecture_cohort)
    await _forget_cached(request, cohort.slug)
    return await _detail(session, cohort)
