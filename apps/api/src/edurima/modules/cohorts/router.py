"""Public catalog endpoints (no login needed), prefix ``/catalog``.

Read-heavy and the same for every visitor, so responses are cached in the
shared store for a short time. Seat counts on cached pages can be up to
``CACHE_TTL_SECONDS`` old; that's only for display, because checkout always
reserves seats atomically in the database.
"""

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Query, Request

from edurima.core.db.deps import ReadSession
from edurima.core.errors import NotFoundError
from edurima.core.pagination import decode_cursor, encode_cursor
from edurima.core.tenancy import current_tenant
from edurima.modules.catalog.schemas import SeriesBadgeOut
from edurima.modules.catalog.series import badges
from edurima.modules.catalog.service import CourseInfo, get_courses, published_course_ids
from edurima.modules.cohorts import service
from edurima.modules.cohorts.pricing import price_now
from edurima.modules.cohorts.schemas import (
    CohortDetailOut,
    CohortPageOut,
    CohortSummaryOut,
    EarlyPriceOut,
    Money,
    SessionOut,
)

router = APIRouter(prefix="/catalog", tags=["catalog"])

CACHE_TTL_SECONDS = 30


def cohort_summary(
    cohort: service.CohortInfo, course: CourseInfo, series: SeriesBadgeOut | None
) -> CohortSummaryOut:
    """Combine cohort and course data; the price is the one checkout asks for now."""
    price = price_now(cohort, course)
    return CohortSummaryOut(
        id=cohort.id,
        slug=cohort.slug,
        name_en=cohort.name_en,
        name_ar=cohort.name_ar,
        course_slug=course.slug,
        course_title_en=course.title_en,
        course_title_ar=course.title_ar,
        kind=course.kind,
        audience=course.audience,
        summary_en=course.summary_en,
        summary_ar=course.summary_ar,
        teaching_language=course.teaching_language,
        status=cohort.status,
        starts_on=cohort.starts_on,
        timezone=cohort.timezone,
        seat_limit=cohort.seat_limit,
        seats_left=cohort.seats_left,
        booking_closes_at=cohort.booking_closes_at,
        price=Money(egp_minor=price.egp_minor, usd_minor=price.usd_minor),
        early=EarlyPriceOut(
            until=price.early_until,
            regular=Money(egp_minor=price.regular_egp_minor, usd_minor=price.regular_usd_minor),
        )
        if price.early_until
        else None,
        series=series,
    )


async def _cached(request: Request, key: str) -> Any | None:
    """Return a cached JSON value for this tenant, or None."""
    raw = await request.app.state.store.get(f"cache:{current_tenant()}:{key}")
    return json.loads(raw) if raw else None


async def _cache(
    request: Request, key: str, value: Any, cohorts: Sequence[CohortSummaryOut]
) -> None:
    """Cache a JSON-serialisable value for this tenant.

    Never past the end of an early price on it: checkout already asks for the
    normal one then (#485).
    """
    now = datetime.now(UTC)
    left = [int((c.early.until - now).total_seconds()) for c in cohorts if c.early]
    ttl = min([CACHE_TTL_SECONDS, *left])
    if ttl < 1:
        return
    await request.app.state.store.set(
        f"cache:{current_tenant()}:{key}", json.dumps(value, default=str), ttl
    )


@router.get("/cohorts")
async def list_cohorts(
    request: Request,
    session: ReadSession,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: str | None = None,
    kind: Literal["live", "workshop"] | None = None,
) -> CohortPageOut:
    """List cohorts open for sale (and full or running ones), with prices and seats left.

    ``kind`` shows only live courses or only workshops (the catalog tabs).
    """
    key = f"cohorts:list:{kind or 'all'}:{limit}:{cursor or ''}"
    if (hit := await _cached(request, key)) is not None:
        return CohortPageOut.model_validate(hit)

    # Fetch one extra row to know whether another page exists.
    course_ids = await published_course_ids(session, kind) if kind else None
    cohorts = await service.list_listed_cohorts(
        session,
        limit=limit + 1,
        after_id=decode_cursor(cursor) if cursor else None,
        course_ids=course_ids,
    )
    page, has_more = cohorts[:limit], len(cohorts) > limit
    # Only cohorts whose course is published appear publicly.
    courses = await get_courses(session, {c.course_id for c in page})
    in_series = await badges(session, set(courses))
    items = [
        cohort_summary(c, courses[c.course_id], in_series.get(c.course_id))
        for c in page
        if c.course_id in courses
        and courses[c.course_id].status == "published"
        # Courses for ages 9 to 17 have their own section (#370).
        and courses[c.course_id].audience == "adult"
    ]
    result = CohortPageOut(
        items=items, next_cursor=encode_cursor(page[-1].id) if has_more and page else None
    )
    await _cache(request, key, result.model_dump(mode="json"), items)
    return result


@router.get("/cohorts/{slug}")
async def get_cohort(slug: str, request: Request, session: ReadSession) -> CohortDetailOut:
    """Return one cohort's page: description, schedule, price and seats left."""
    key = f"cohorts:detail:{slug}"
    if (hit := await _cached(request, key)) is not None:
        return CohortDetailOut.model_validate(hit)

    cohort = await service.get_listed_cohort_by_slug(session, slug)
    course = (await get_courses(session, {cohort.course_id})).get(cohort.course_id)
    # Hide cohorts of unpublished courses as if they didn't exist.
    if course is None or course.status != "published":
        raise NotFoundError("Cohort not found.")
    sessions = await service.get_schedule(session, cohort.id)
    in_series = await badges(session, {course.id})
    result = CohortDetailOut(
        **cohort_summary(cohort, course, in_series.get(course.id)).model_dump(),
        description_en=course.description_en,
        description_ar=course.description_ar,
        sessions=[
            SessionOut(
                position=s.position,
                title_en=s.title_en,
                title_ar=s.title_ar,
                starts_at=s.starts_at,
                duration_minutes=s.duration_minutes,
            )
            for s in sessions
            if s.status != "cancelled"
        ],
    )
    await _cache(request, key, result.model_dump(mode="json"), [result])
    return result
