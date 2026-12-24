"""Admin endpoints for series of courses (#324). Admin role only.

Course endpoints live in ``cohorts/admin_router.py`` because they show cohort
counts; a series needs only the catalog. The rules are in ``series.py``.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import changed, snapshot
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import Principal, require_role
from edurima.modules.catalog import series
from edurima.modules.catalog.schemas import (
    AdminSeriesCourseOut,
    AdminSeriesCoursesIn,
    AdminSeriesIn,
    AdminSeriesOut,
    AdminSeriesPatch,
)
from edurima.modules.catalog.series import CoursePlace, SeriesInfo

router = APIRouter(prefix="/admin/series", tags=["admin"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]


def _out(info: SeriesInfo) -> AdminSeriesOut:
    """A series as the admin pages show it."""
    return AdminSeriesOut(
        id=info.id,
        slug=info.slug,
        status=info.status,
        on_sale=info.on_sale,
        title_en=info.title_en,
        title_ar=info.title_ar,
        summary_en=info.summary_en,
        summary_ar=info.summary_ar,
        description_en=info.description_en,
        description_ar=info.description_ar,
        price_egp_minor=info.price_egp_minor,
        price_usd_minor=info.price_usd_minor,
        courses=[
            AdminSeriesCourseOut(
                course_id=m.course.id,
                kind=m.course.kind,
                status=m.course.status,
                title_en=m.course.title_en,
                title_ar=m.course.title_ar,
                price_egp_minor=m.course.price_egp_minor,
                price_usd_minor=m.course.price_usd_minor,
                level_en=m.level_en,
                level_ar=m.level_ar,
            )
            for m in info.members
        ],
    )


def _places(info: SeriesInfo) -> dict[str, Any]:
    """The courses of a series, in order, for the audit log."""
    return {
        "courses": [
            {"title_en": m.course.title_en, "level_en": m.level_en, "level_ar": m.level_ar}
            for m in info.members
        ]
    }


@router.get("")
async def admin_list_series(_: AdminUser, session: ReadSession) -> list[AdminSeriesOut]:
    """Every series, any status, newest first."""
    return [_out(info) for info in await series.list_series(session)]


@router.post("", status_code=status.HTTP_201_CREATED)
async def admin_create_series(
    body: AdminSeriesIn, request: Request, admin: AdminUser, session: WriteSession
) -> AdminSeriesOut:
    """Create a draft series; audited with its prices."""
    fields = body.model_dump()
    info = await series.create_series(session, fields)
    await audit(
        session,
        request,
        admin,
        action="series.create",
        target_type="series",
        target_id=info.id,
        after=snapshot(info, fields),
    )
    return _out(info)


@router.get("/{series_id}")
async def admin_get_series(series_id: UUID, _: AdminUser, session: ReadSession) -> AdminSeriesOut:
    """One series with its courses."""
    return _out(await series.get_series(session, series_id))


@router.patch("/{series_id}")
async def admin_update_series(
    series_id: UUID,
    body: AdminSeriesPatch,
    request: Request,
    admin: AdminUser,
    session: WriteSession,
) -> AdminSeriesOut:
    """Edit, publish or archive a series; audited."""
    # No column takes null, so null means "not changed".
    changes = body.model_dump(exclude_none=True)
    before = snapshot(await series.get_series(session, series_id), changes)
    info = await series.update_series(session, series_id, changes)
    # The form sends every field; log only the ones that differ.
    before, after = changed(before, snapshot(info, changes))
    await audit(
        session,
        request,
        admin,
        action="series.update",
        target_type="series",
        target_id=series_id,
        before=before,
        after=after,
    )
    return _out(info)


@router.put("/{series_id}/courses")
async def admin_set_series_courses(
    series_id: UUID,
    body: AdminSeriesCoursesIn,
    request: Request,
    admin: AdminUser,
    session: WriteSession,
) -> AdminSeriesOut:
    """Replace the courses, their order and level names; audited."""
    before = _places(await series.get_series(session, series_id))
    info = await series.set_courses(
        session,
        series_id,
        [CoursePlace(c.course_id, c.level_en.strip(), c.level_ar.strip()) for c in body.courses],
    )
    await audit(
        session,
        request,
        admin,
        action="series.courses",
        target_type="series",
        target_id=series_id,
        before=before,
        after=_places(info),
    )
    return _out(info)
