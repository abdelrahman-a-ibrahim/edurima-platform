"""Admin endpoints for courses, cohorts, lectures, instructors and recordings. Admin role only.

Lectures #113, instructors #255, lecture recordings #163.

Writes clear the public catalog cache for the cohort, so its page shows the
change at once (other catalog pages refresh within ``CACHE_TTL_SECONDS``).
"""

import csv
import io
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import BadRequestError, ConflictError
from edurima.core.logging import get_logger
from edurima.core.spreadsheet import UTF8_BOM, safe_cell
from edurima.core.storage import Storage
from edurima.core.tenancy import current_tenant
from edurima.modules.admin.service import record as audit
from edurima.modules.admin.service import snapshot
from edurima.modules.auth.deps import AppSettings, Principal, require_role
from edurima.modules.auth.service import find_user_by_email, get_user_contacts
from edurima.modules.catalog import admin as course_admin
from edurima.modules.catalog import copies
from edurima.modules.catalog.models import Course
from edurima.modules.catalog.service import CourseInfo, get_courses
from edurima.modules.cohorts import admin, attendance
from edurima.modules.cohorts import copies as cohort_copies
from edurima.modules.cohorts.admin_schemas import (
    AdminAttendanceOut,
    AdminCohortCopyIn,
    AdminCohortDetailOut,
    AdminCohortIn,
    AdminCohortOut,
    AdminCohortPatch,
    AdminCourseDetailOut,
    AdminCourseIn,
    AdminCourseOut,
    AdminCoursePatch,
    AdminEarlyPriceIn,
    AdminEarlyPriceOut,
    AdminInstructorIn,
    AdminInstructorOut,
    AdminRecordingIn,
    AdminRecordingUploadOut,
    AdminSessionIn,
    AdminSessionOut,
    AdminSessionPatch,
)
from edurima.modules.cohorts.models import Cohort, CohortSession
from edurima.modules.cohorts.pricing import price_now
from edurima.modules.media import service as media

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
        has_recording=s.recording_key is not None,
    )


async def _instructors(session: AsyncSession, cohort_id: UUID) -> list[AdminInstructorOut]:
    """The cohort's instructors with their names and emails, in assignment order."""
    ids = await admin.list_instructor_ids(session, cohort_id)
    contacts = await get_user_contacts(session, set(ids))
    return [
        AdminInstructorOut(user_id=i, email=contacts[i].email, full_name=contacts[i].full_name)
        for i in ids
        if i in contacts
    ]


def _early_out(c: Cohort, course: CourseInfo | None) -> AdminEarlyPriceOut | None:
    """The early price that is set, also when it is over (#485)."""
    if c.early_until is None or c.early_price_egp_minor is None:
        return None
    return AdminEarlyPriceOut(
        price_egp_minor=c.early_price_egp_minor,
        price_usd_minor=c.early_price_usd_minor,
        until=c.early_until,
        active=course is not None and price_now(c, course).early_until is not None,
    )


async def _detail(session: AsyncSession, cohort: Cohort) -> AdminCohortDetailOut:
    """A cohort with its course titles, lectures and instructors."""
    course = (await get_courses(session, {cohort.course_id})).get(cohort.course_id)
    lectures = await admin.list_session_rows(session, cohort.id)
    row = _cohort_out(cohort, course, len(lectures))
    return AdminCohortDetailOut(
        **row.model_dump(),
        sessions=[_session_out(s) for s in lectures],
        instructors=await _instructors(session, cohort.id),
        early=_early_out(cohort, course),
    )


async def forget_cached(request: Request, *slugs: str) -> None:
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


# ------------------------------------------------------------------ Courses (#213)
def _course_row(c: Course, cohorts: int) -> AdminCourseOut:
    """One course row."""
    return AdminCourseOut(
        id=c.id,
        slug=c.slug,
        kind=c.kind,
        title_en=c.title_en,
        title_ar=c.title_ar,
        status=c.status,
        price_egp_minor=c.price_egp_minor,
        price_usd_minor=c.price_usd_minor,
        cohort_count=cohorts,
        audience=c.audience,
    )


def _course_detail(c: Course, cohorts: int) -> AdminCourseDetailOut:
    """A course with all its texts."""
    return AdminCourseDetailOut(
        **_course_row(c, cohorts).model_dump(),
        summary_en=c.summary_en,
        summary_ar=c.summary_ar,
        description_en=c.description_en,
        description_ar=c.description_ar,
        teaching_language=c.teaching_language,
        app_only=c.app_only,
    )


@router.get("/courses")
async def admin_list_courses(admin_user: AdminUser, session: ReadSession) -> list[AdminCourseOut]:
    """All courses (any status) with their cohort counts."""
    counts = await admin.cohort_counts(session)
    return [
        _course_row(c, counts.get(c.id, 0)) for c in await course_admin.list_course_rows(session)
    ]


@router.post("/courses", status_code=201)
async def admin_create_course(
    body: AdminCourseIn, request: Request, admin_user: AdminUser, session: WriteSession
) -> AdminCourseDetailOut:
    """Create a course (draft by default); audited with its prices (#153)."""
    fields = body.model_dump()
    course = await course_admin.create_course(session, fields)
    log.info("admin_course_created", admin_id=str(admin_user.user_id), course_id=str(course.id))
    await audit(
        session,
        request,
        admin_user,
        action="course.create",
        target_type="course",
        target_id=course.id,
        after=snapshot(course, fields),
    )
    return _course_detail(course, 0)


@router.post("/courses/{course_id}/recorded-copy", status_code=201)
async def admin_make_recorded(
    course_id: UUID, request: Request, admin_user: AdminUser, session: WriteSession
) -> AdminCourseDetailOut:
    """Start the recorded version of a live course, as a draft (#403). Audited."""
    course = await copies.make_recorded(session, course_id)
    log.info("admin_course_created", admin_id=str(admin_user.user_id), course_id=str(course.id))
    await audit(
        session,
        request,
        admin_user,
        action="course.create",
        target_type="course",
        target_id=course.id,
        # Texts are the other course's, so the log only says which one.
        after={"slug": course.slug, "kind": course.kind, "copied_from": str(course_id)},
    )
    return _course_detail(course, 0)


@router.get("/courses/{course_id}")
async def admin_get_course(
    course_id: UUID, admin_user: AdminUser, session: ReadSession
) -> AdminCourseDetailOut:
    """A course with all its texts."""
    course = await course_admin.get_course_row(session, course_id)
    return _course_detail(course, (await admin.cohort_counts(session)).get(course.id, 0))


@router.patch("/courses/{course_id}")
async def admin_update_course(
    course_id: UUID,
    body: AdminCoursePatch,
    request: Request,
    admin_user: AdminUser,
    session: WriteSession,
) -> AdminCourseDetailOut:
    """Edit, publish or archive a course; clears its cohorts' cached pages."""
    changes = body.model_dump(exclude_unset=True)
    count = (await admin.cohort_counts(session)).get(course_id, 0)
    # Changed fields as they were, for the audit trail (#153).
    before = snapshot(await course_admin.get_course_row(session, course_id), changes)
    course = await course_admin.update_course(session, course_id, changes, cohort_count=count)
    await audit(
        session,
        request,
        admin_user,
        action="course.update",
        target_type="course",
        target_id=course_id,
        before=before,
        after=snapshot(course, changes),
    )
    await forget_cached(request, *await admin.cohort_slugs_of_course(session, course_id))
    log.info(
        "admin_course_updated",
        admin_id=str(admin_user.user_id),
        course_id=str(course_id),
        fields=sorted(changes),
    )
    return _course_detail(course, count)


# ------------------------------------------------------------------ Cohorts
@router.get("/cohorts")
async def admin_list_cohorts(admin_user: AdminUser, session: ReadSession) -> list[AdminCohortOut]:
    """Every cohort (drafts included), newest start first."""
    rows = await admin.list_cohort_rows(session)
    courses = await get_courses(session, {c.course_id for c, _ in rows})
    return [_cohort_out(c, courses.get(c.course_id), n) for c, n in rows]


@router.post("/cohorts", status_code=201)
async def admin_create_cohort(
    body: AdminCohortIn, request: Request, admin_user: AdminUser, session: WriteSession
) -> AdminCohortDetailOut:
    """Create a draft cohort; audited with its seats and price overrides (#153)."""
    await _course(session, body.course_id)
    fields = body.model_dump()
    cohort = await admin.create_cohort(session, **fields)
    log.info("admin_cohort_created", admin_id=str(admin_user.user_id), cohort_id=str(cohort.id))
    await audit(
        session,
        request,
        admin_user,
        action="cohort.create",
        target_type="cohort",
        target_id=cohort.id,
        after=snapshot(cohort, fields),
    )
    return await _detail(session, cohort)


@router.post("/cohorts/{cohort_id}/copy", status_code=201)
async def admin_copy_cohort(
    cohort_id: UUID,
    body: AdminCohortCopyIn,
    request: Request,
    admin_user: AdminUser,
    session: WriteSession,
) -> AdminCohortDetailOut:
    """A draft with the same lectures, seats, prices and instructors, on new days (#447)."""
    source = await admin.get_cohort_row(session, cohort_id)
    fields = body.model_dump()
    # Somebody who stopped being an instructor since then doesn't come along.
    ids = await admin.list_instructor_ids(session, cohort_id)
    accounts = await get_user_contacts(session, set(ids))
    teachers = [i for i in ids if i in accounts and accounts[i].role == "instructor"]
    copy = await cohort_copies.copy_cohort(session, source, **fields, instructor_ids=teachers)
    detail = await _detail(session, copy)
    await audit(
        session,
        request,
        admin_user,
        action="cohort.copy",
        target_type="cohort",
        target_id=copy.id,
        after={
            "copied_from": str(cohort_id),
            "lectures": detail.session_count,
            **snapshot(copy, fields),
        },
    )
    return detail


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
    # Changed fields as they were (taken now: the row is updated in place) (#153).
    audit_before = snapshot(before, changes)
    course = await _course(session, changes.get("course_id") or before.course_id)
    cohort = await admin.update_cohort(
        session, cohort_id, changes, course_price_egp_minor=course.price_egp_minor
    )
    await audit(
        session,
        request,
        admin_user,
        action="cohort.update",
        target_type="cohort",
        target_id=cohort_id,
        before=audit_before,
        after=snapshot(cohort, changes),
    )
    await forget_cached(request, old_slug, cohort.slug)
    log.info(
        "admin_cohort_updated",
        admin_id=str(admin_user.user_id),
        cohort_id=str(cohort_id),
        fields=sorted(changes),
    )
    return await _detail(session, cohort)


# ------------------------------------------------------------------ Early price (#485)
EARLY = ("early_price_egp_minor", "early_price_usd_minor", "early_until")


async def _audit_early(
    session: AsyncSession,
    request: Request,
    admin_user: Principal,
    cohort: Cohort,
    before: dict[str, Any],
) -> None:
    """Write the change down, and show it on the public pages at once."""
    await audit(
        session,
        request,
        admin_user,
        action="cohort.early_price",
        target_type="cohort",
        target_id=cohort.id,
        before=before,
        after=snapshot(cohort, EARLY),
    )
    await forget_cached(request, cohort.slug)


@router.put("/cohorts/{cohort_id}/early-price")
async def admin_set_early_price(
    cohort_id: UUID,
    body: AdminEarlyPriceIn,
    request: Request,
    admin_user: AdminUser,
    session: WriteSession,
) -> AdminCohortDetailOut:
    """Sell places in the group for less until a moment. Replaces an earlier one."""
    cohort = await admin.get_cohort_row(session, cohort_id)
    before = snapshot(cohort, EARLY)
    course = await _course(session, cohort.course_id)
    await admin.set_early_price(session, cohort, **body.model_dump(), course=course)
    await _audit_early(session, request, admin_user, cohort, before)
    return await _detail(session, cohort)


@router.delete("/cohorts/{cohort_id}/early-price")
async def admin_end_early_price(
    cohort_id: UUID, request: Request, admin_user: AdminUser, session: WriteSession
) -> AdminCohortDetailOut:
    """Back to the normal price now. Repeating it changes nothing."""
    cohort = await admin.get_cohort_row(session, cohort_id)
    if cohort.early_until is not None:
        before = snapshot(cohort, EARLY)
        await admin.end_early_price(session, cohort)
        await _audit_early(session, request, admin_user, cohort, before)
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
    """Add a lecture; returns the cohort with its renumbered lectures. Audited (#153)."""
    fields = body.model_dump()
    lecture = await admin.add_session(session, cohort_id, **fields)
    await audit(
        session,
        request,
        admin_user,
        action="session.create",
        target_type="session",
        target_id=lecture.id,
        after={"cohort_id": str(cohort_id), **snapshot(lecture, fields)},
    )
    cohort = await admin.get_cohort_row(session, cohort_id)
    await forget_cached(request, cohort.slug)
    return await _detail(session, cohort)


@router.patch("/sessions/{session_id}")
async def admin_update_session(
    session_id: UUID,
    body: AdminSessionPatch,
    request: Request,
    admin_user: AdminUser,
    session: WriteSession,
) -> AdminCohortDetailOut:
    """Edit or cancel an upcoming lecture. Audited (#153)."""
    changes = body.model_dump(exclude_unset=True)
    before = snapshot(await admin.get_session_row(session, session_id), changes)
    lecture = await admin.update_session(session, session_id, changes)
    await audit(
        session,
        request,
        admin_user,
        action="session.update",
        target_type="session",
        target_id=session_id,
        before=before,
        after=snapshot(lecture, changes),
    )
    cohort = await admin.get_cohort_row(session, lecture.cohort_id)
    await forget_cached(request, cohort.slug)
    return await _detail(session, cohort)


@router.delete("/sessions/{session_id}")
async def admin_delete_session(
    session_id: UUID,
    request: Request,
    admin_user: AdminUser,
    session: WriteSession,
    storage: Storage,
) -> AdminCohortDetailOut:
    """Delete a lecture of a cohort nobody booked yet. Audited with what was removed (#153)."""
    lecture_cohort = (await admin.get_cohort_row_for_session(session, session_id)).id
    removed = snapshot(
        await admin.get_session_row(session, session_id),
        ("title_en", "title_ar", "starts_at", "duration_minutes"),
    )
    recording_key = (await admin.get_session_row(session, session_id)).recording_key
    await admin.delete_session(session, session_id)
    # The lecture is gone, so its recording file goes too.
    if recording_key:
        await media.delete_recording(storage, recording_key)
    await audit(
        session,
        request,
        admin_user,
        action="session.delete",
        target_type="session",
        target_id=session_id,
        before={"cohort_id": str(lecture_cohort), **removed},
    )
    cohort = await admin.get_cohort_row(session, lecture_cohort)
    await forget_cached(request, cohort.slug)
    return await _detail(session, cohort)


# ------------------------------------------------------------------ Recordings (#163)
@router.post("/sessions/{session_id}/recording/upload")
async def admin_start_recording_upload(
    session_id: UUID,
    admin_user: AdminUser,
    session: ReadSession,
    settings: AppSettings,
    storage: Storage,
) -> AdminRecordingUploadOut:
    """Presign the upload of a lecture recording straight to private storage.

    Nothing changes until the upload is confirmed, so an abandoned upload
    never replaces the current recording.
    """
    lecture = await admin.get_session_row(session, session_id)
    ticket = media.create_recording_upload(
        storage, settings, tenant_id=current_tenant(), session_id=lecture.id
    )
    return AdminRecordingUploadOut(
        key=ticket.key, url=ticket.url, headers=ticket.headers, expires_at=ticket.expires_at
    )


@router.put("/sessions/{session_id}/recording")
async def admin_attach_recording(
    session_id: UUID,
    body: AdminRecordingIn,
    request: Request,
    admin_user: AdminUser,
    session: WriteSession,
    settings: AppSettings,
    storage: Storage,
) -> AdminCohortDetailOut:
    """Attach an uploaded recording to its lecture (replacing any old one). Audited."""
    lecture = await admin.get_session_row(session, session_id)
    await media.verify_recording_upload(
        storage, settings, tenant_id=current_tenant(), session_id=lecture.id, key=body.key
    )
    old_key, lecture.recording_key = lecture.recording_key, body.key
    # Students hear about the first recording, not about a better copy of it (#455).
    if old_key is None:
        lecture.recording_news_at = datetime.now(UTC)
    await audit(
        session,
        request,
        admin_user,
        action="session.recording.attach",
        target_type="session",
        target_id=session_id,
        before={"has_recording": old_key is not None},
        after={"has_recording": True},
    )
    # The old file is deleted only after the new one is in place.
    if old_key and old_key != body.key:
        await media.delete_recording(storage, old_key)
    log.info("recording_attached", session_id=str(session_id))
    return await _detail(session, await admin.get_cohort_row(session, lecture.cohort_id))


@router.delete("/sessions/{session_id}/recording")
async def admin_remove_recording(
    session_id: UUID,
    request: Request,
    admin_user: AdminUser,
    session: WriteSession,
    storage: Storage,
) -> AdminCohortDetailOut:
    """Remove a lecture's recording and delete the file. Audited."""
    lecture = await admin.get_session_row(session, session_id)
    if lecture.recording_key:
        await media.delete_recording(storage, lecture.recording_key)
        lecture.recording_key = None
        lecture.recording_news_at = None
        await audit(
            session,
            request,
            admin_user,
            action="session.recording.remove",
            target_type="session",
            target_id=session_id,
            before={"has_recording": True},
            after={"has_recording": False},
        )
    return await _detail(session, await admin.get_cohort_row(session, lecture.cohort_id))


# ------------------------------------------------------------------ Instructors (#255)
@router.post("/cohorts/{cohort_id}/instructors", status_code=201)
async def admin_assign_instructor(
    cohort_id: UUID,
    body: AdminInstructorIn,
    request: Request,
    admin_user: AdminUser,
    session: WriteSession,
) -> AdminCohortDetailOut:
    """Assign an instructor account to teach this cohort. Audited.

    The account must exist, be active and have the instructor role: admins
    already reach every cohort, and students can't teach.
    """
    account = await find_user_by_email(session, str(body.email))
    if account is None or not account.is_active:
        raise BadRequestError("No active account with this email.", reason="unknown_user")
    if account.role != "instructor":
        raise ConflictError("This account isn't an instructor.", reason="not_instructor")
    await admin.assign_instructor(session, cohort_id, account.user_id)
    await audit(
        session,
        request,
        admin_user,
        action="cohort.instructor_add",
        target_type="cohort",
        target_id=cohort_id,
        after={"user_id": str(account.user_id), "email": account.email},
    )
    return await _detail(session, await admin.get_cohort_row(session, cohort_id))


@router.delete("/cohorts/{cohort_id}/instructors/{user_id}")
async def admin_remove_instructor(
    cohort_id: UUID, user_id: UUID, request: Request, admin_user: AdminUser, session: WriteSession
) -> AdminCohortDetailOut:
    """Unassign an instructor; they lose access to the cohort at once. Audited."""
    removed = (await get_user_contacts(session, {user_id})).get(user_id)
    await admin.remove_instructor(session, cohort_id, user_id)
    await audit(
        session,
        request,
        admin_user,
        action="cohort.instructor_remove",
        target_type="cohort",
        target_id=cohort_id,
        before={"user_id": str(user_id), "email": removed.email if removed else None},
    )
    return await _detail(session, await admin.get_cohort_row(session, cohort_id))


# ------------------------------------------------------------------ Attendance (#176)
def _attendance_out(r: attendance.AttendanceRow) -> AdminAttendanceOut:
    """One report line for the API."""
    t = r.totals
    return AdminAttendanceOut(
        user_id=r.user_id,
        name=r.name,
        email=r.email,
        enrolled=r.enrolled,
        attended=r.attended,
        first_joined_at=t.first_joined_at if t else None,
        last_left_at=t.last_left_at if t else None,
        minutes=t.minutes if t else 0,
        joins=t.joins if t else 0,
        overlapping=t.overlapping if t else False,
        in_room=t.in_room if t else False,
    )


@router.get("/sessions/{session_id}/attendance")
async def admin_session_attendance(
    session_id: UUID, admin_user: AdminUser, session: ReadSession
) -> list[AdminAttendanceOut]:
    """Who attended a lecture, from the Jitsi join and leave events."""
    lecture = await admin.get_session_row(session, session_id)
    return [_attendance_out(r) for r in await attendance.attendance_report(session, lecture)]


@router.get("/sessions/{session_id}/attendance.csv", response_class=Response)
async def admin_export_attendance(
    session_id: UUID, admin_user: AdminUser, session: ReadSession
) -> Response:
    """The same report as a CSV file for Excel (UTF-8 with BOM, cohort's time zone)."""
    lecture = await admin.get_session_row(session, session_id)
    cohort = await admin.get_cohort_row(session, lecture.cohort_id)
    tz = ZoneInfo(cohort.timezone)
    rows = await attendance.attendance_report(session, lecture)

    def when(value: datetime | None) -> str:
        """A time in the cohort's zone, or empty."""
        return value.astimezone(tz).strftime("%Y-%m-%d %H:%M") if value else ""

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "Name",
            "Email",
            "Enrolled",
            "Attended",
            f"First joined ({cohort.timezone})",
            f"Last left ({cohort.timezone})",
            "Minutes",
            "Joins",
            "Two devices at once",
        ]
    )
    for r in rows:
        t = r.totals
        writer.writerow(
            [
                safe_cell(r.name),
                safe_cell(r.email),
                "yes" if r.enrolled else "no",
                "yes" if r.attended else "no",
                when(t.first_joined_at) if t else "",
                when(t.last_left_at) if t else "",
                t.minutes if t else 0,
                t.joins if t else 0,
                "yes" if t and t.overlapping else "no",
            ]
        )
    filename = f"{cohort.slug}-lecture-{lecture.position}-attendance.csv"
    return Response(
        content=(UTF8_BOM + buffer.getvalue()).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
