"""Endpoints for enrolled students and instructors.

Covers: my cohorts, schedule, join, lecture recordings (#163), calendar export,
the waitlist of a full cohort (#127), and instructor start/end.

Access to a cohort's sessions requires an active enrollment, being assigned to
teach it (instructors, #255), or the admin role. Unknown and forbidden cohorts
both answer 404 so ids can't be probed.
"""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import ForbiddenError, NotFoundError, UnauthorizedError
from edurima.core.storage import Storage
from edurima.modules.auth.deps import AppSettings, CurrentUser, Principal
from edurima.modules.auth.managed import get_child
from edurima.modules.auth.service import get_user_contact
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts import alerts, live, service
from edurima.modules.cohorts.access import ensure_access, ensure_teaches
from edurima.modules.cohorts.feedback_router import MyFeedbackOut, my_feedback
from edurima.modules.cohorts.files_router import SessionFileOut, files_of
from edurima.modules.cohorts.ics import GroupLectures, build_calendar
from edurima.modules.cohorts.messages_router import CohortMessageOut, messages_of
from edurima.modules.family.places import student_for
from edurima.modules.family.service import is_young
from edurima.modules.learning.service import has_cohort_access, list_user_cohorts
from edurima.modules.media import service as media

router = APIRouter(tags=["live sessions"])


class SessionStatusOut(BaseModel):
    """A session as an enrolled student sees it."""

    id: UUID
    position: int
    title_en: str
    title_ar: str
    starts_at: datetime
    duration_minutes: int
    status: str
    join_available: bool
    # "open", "not_open_yet", "ended" or "cancelled".
    join_reason: str
    # A recording can be watched (#163).
    has_recording: bool
    # Slides, code and other files of the lecture (#424).
    files: list[SessionFileOut]
    # The student was there and can say how it was, or did (#437).
    feedback: MyFeedbackOut | None


class MyCohortOut(BaseModel):
    """A cohort on the student's dashboard."""

    id: UUID
    slug: str
    name_en: str
    name_ar: str
    status: str
    # Why the group was called off; empty unless it was (#465).
    cancel_reason: str = ""
    timezone: str
    # Its recordings play only in our apps (#170).
    app_only: bool
    sessions: list[SessionStatusOut]
    # What its instructors wrote to the group, newest first (#433).
    messages: list[CohortMessageOut]


class WaitlistOut(BaseModel):
    """The student's place on a full cohort's waitlist."""

    # "waiting" (in the queue) or "offered" (a seat is held for them).
    status: str
    # 1 = next in line; null while a seat is offered.
    position: int | None
    # Start checkout before this moment to keep the held seat; null unless offered.
    offer_expires_at: datetime | None


class AlertOut(BaseModel):
    """Whether the student is told when a group of the course opens (#371)."""

    on: bool


class RecordingOut(BaseModel):
    """A short-lived URL to stream a lecture recording (#163).

    Fetch a new one after ``renew_after`` (and whenever playback fails). The
    lifetime is minutes, never the video length.
    """

    url: str
    expires_at: datetime
    renew_after: datetime


class JoinOut(BaseModel):
    """Everything the web page needs to open the Jitsi room."""

    domain: str
    room: str
    # For ages 9 to 17: the page turns private chat off and starts with cameras closed.
    young: bool
    jwt: str
    expires_at: datetime


async def _sessions_out(
    session: ReadSession, settings: AppSettings, cohort_id: UUID, *, student_id: UUID | None
) -> list[SessionStatusOut]:
    """The group's lectures; ``student_id`` is None for its own instructor."""
    out = []
    schedule = await service.get_schedule(session, cohort_id)
    ids = [info.id for info in schedule]
    files = await files_of(session, ids)
    feedback = await my_feedback(session, settings, student_id, ids) if student_id else {}
    for info in schedule:
        record = await live.get_session(session, info.id)
        window = live.join_window(record, settings)
        out.append(
            SessionStatusOut(
                id=info.id,
                position=info.position,
                title_en=info.title_en,
                title_ar=info.title_ar,
                starts_at=info.starts_at,
                duration_minutes=info.duration_minutes,
                status=info.status,
                join_available=window.open,
                join_reason=window.reason,
                has_recording=record.recording_key is not None,
                files=files.get(info.id, []),
                feedback=feedback.get(info.id),
            )
        )
    return out


@router.get("/me/cohorts")
async def my_cohorts(
    user: CurrentUser, session: ReadSession, settings: AppSettings
) -> list[MyCohortOut]:
    """The caller's cohorts with their full schedule and join status.

    Students see the cohorts they are enrolled in; instructors also see the
    cohorts they teach (#255).
    """
    cohort_ids = await list_user_cohorts(session, user.user_id)
    taught: list[UUID] = []
    if user.role == "instructor":
        taught = await service.taught_cohort_ids(session, user.user_id)
        cohort_ids = [*cohort_ids, *(c for c in taught if c not in cohort_ids)]
    messages = await messages_of(session, cohort_ids)
    result = []
    for cohort_id in cohort_ids:
        cohort = await service.get_cohort(session, cohort_id)
        course = (await get_courses(session, {cohort.course_id}))[cohort.course_id]
        result.append(
            MyCohortOut(
                id=cohort.id,
                slug=cohort.slug,
                name_en=cohort.name_en,
                name_ar=cohort.name_ar,
                status=cohort.status,
                cancel_reason=cohort.cancel_reason or "",
                timezone=cohort.timezone,
                app_only=course.app_only,
                sessions=await _sessions_out(
                    session,
                    settings,
                    cohort.id,
                    student_id=None if cohort.id in taught else user.user_id,
                ),
                messages=messages.get(cohort.id, []),
            )
        )
    return result


@router.post("/sessions/{session_id}/join")
async def join_session(
    session_id: UUID, user: CurrentUser, session: ReadSession, settings: AppSettings
) -> JoinOut:
    """Issue a personal, short-lived Jitsi entry ticket (call again on every reconnect)."""
    record = await live.get_session(session, session_id)
    await ensure_access(session, user, record.cohort_id)
    contact = await get_user_contact(session, user.user_id)
    if contact is None:
        raise UnauthorizedError()
    cohort = await service.get_cohort(session, record.cohort_id)
    course = (await get_courses(session, {cohort.course_id}))[cohort.course_id]
    young_room = course.audience == "young"
    ticket = live.issue_join_ticket(
        settings,
        record,
        user_id=user.user_id,
        name=contact.full_name,
        email=contact.email,
        role=user.role,
        young=young_room or await is_young(session, user.user_id),
    )
    return JoinOut(
        young=young_room,
        domain=ticket.domain,
        room=ticket.room,
        jwt=ticket.token,
        expires_at=ticket.expires_at,
    )


@router.get("/sessions/{session_id}/recording")
async def recording_url(
    session_id: UUID,
    user: CurrentUser,
    session: ReadSession,
    settings: AppSettings,
    storage: Storage,
) -> RecordingOut:
    """A fresh streaming URL for a lecture recording (enrolled students and staff).

    Watching is unlimited while the enrollment lasts. Not enrolled, unknown
    lecture, or no recording yet all answer 404. Recordings of an app-only course
    (#170) are refused here, except to admins.
    """
    record = await live.get_session(session, session_id)
    await ensure_access(session, user, record.cohort_id)
    if record.recording_key is None:
        raise NotFoundError("Recording not found.")
    if user.role != "admin":
        cohort = await service.get_cohort(session, record.cohort_id)
        course = (await get_courses(session, {cohort.course_id}))[cohort.course_id]
        if course.app_only:
            raise ForbiddenError("This recording plays only in the app.", reason="app_only")
    ticket = media.playback_ticket(storage, settings, record.recording_key)
    return RecordingOut(
        url=ticket.url, expires_at=ticket.expires_at, renew_after=ticket.renew_after
    )


@router.get("/me/cohorts/{cohort_id}/calendar.ics")
async def cohort_calendar(
    cohort_id: UUID, user: CurrentUser, session: ReadSession, settings: AppSettings
) -> Response:
    """Download the cohort schedule for Google Calendar, Outlook or Apple Calendar."""
    await ensure_access(session, user, cohort_id)
    cohort = await service.get_cohort(session, cohort_id)
    schedule = await service.get_schedule(session, cohort_id)
    body = build_calendar(
        name=cohort.name_en,
        groups=[GroupLectures(cohort.name_en, schedule)],
        dashboard_url=f"{settings.web_base_url}/dashboard",
    )
    return Response(
        body,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{cohort.slug}.ics"'},
    )


@router.post("/instructor/sessions/{session_id}/start", status_code=204)
async def start_session(session_id: UUID, user: CurrentUser, session: WriteSession) -> None:
    """Instructor marks the session live (only in a cohort they teach)."""
    record = await live.get_session(session, session_id)
    await ensure_teaches(session, user, record.cohort_id)
    live.start_session(record)


@router.post("/instructor/sessions/{session_id}/end", status_code=204)
async def end_session(session_id: UUID, user: CurrentUser, session: WriteSession) -> None:
    """Instructor ends the session; joining closes for everyone (cohorts they teach only)."""
    record = await live.get_session(session, session_id)
    await ensure_teaches(session, user, record.cohort_id)
    live.end_session(record)


def _waitlist_out(status: service.WaitlistStatus) -> WaitlistOut:
    """API shape of a waitlist place."""
    return WaitlistOut(
        status=status.status, position=status.position, offer_expires_at=status.offer_expires_at
    )


async def _learner(session: AsyncSession, user: Principal, student_id: UUID | None) -> UUID:
    """The caller, or their own child; somebody else's child is a 404 (#374)."""
    if student_id is None or student_id == user.user_id:
        return user.user_id
    return (await get_child(session, user.user_id, student_id, lock=False)).id


@router.get("/cohorts/{cohort_id}/waitlist")
async def my_waitlist_place(
    cohort_id: UUID, user: CurrentUser, session: ReadSession, student_id: UUID | None = None
) -> WaitlistOut | None:
    """The place of the caller, or of their child, on this cohort's waitlist (null = not on it)."""
    learner = await _learner(session, user, student_id)
    status = await service.get_waitlist_status(session, cohort_id, learner)
    return _waitlist_out(status) if status else None


@router.post("/cohorts/{cohort_id}/waitlist")
async def join_waitlist(
    cohort_id: UUID,
    user: CurrentUser,
    session: WriteSession,
    settings: AppSettings,
    student_id: UUID | None = None,
) -> WaitlistOut:
    """Join a full cohort's waitlist (calling again returns the same place).

    A guardian names the child (``student_id``) for a course for ages 9 to 17 (#374).
    """
    learner = await _learner(session, user, student_id)
    # Students who already have a seat don't queue for another one.
    if await has_cohort_access(session, learner, cohort_id):
        raise service.AlreadyInCohortError()
    cohort = await service.get_cohort(session, cohort_id)
    await student_for(
        session,
        settings,
        caller_id=user.user_id,
        student_id=learner,
        course_id=cohort.course_id,
        starts_on=cohort.starts_on,
        # Waiting costs nothing; the guardian pays when a seat comes.
        paying=False,
    )
    return _waitlist_out(await service.join_waitlist(session, cohort_id, learner))


@router.delete("/cohorts/{cohort_id}/waitlist", status_code=204)
async def leave_waitlist(
    cohort_id: UUID, user: CurrentUser, session: WriteSession, student_id: UUID | None = None
) -> None:
    """Leave the waitlist; a seat held for the student moves to the next person."""
    await service.leave_waitlist(session, cohort_id, await _learner(session, user, student_id))


# ------------------------------------------------------------------ Group alerts (#371)
@router.get("/courses/{course_id}/alert")
async def my_alert(course_id: UUID, user: CurrentUser, session: ReadSession) -> AlertOut:
    """Whether the student asked to hear when a group opens."""
    return AlertOut(on=await alerts.is_on(session, course_id, user.user_id))


@router.put("/courses/{course_id}/alert")
async def turn_alert_on(course_id: UUID, user: CurrentUser, session: WriteSession) -> AlertOut:
    """Ask for one email when a group of this course opens."""
    await alerts.turn_on(session, course_id, user.user_id)
    return AlertOut(on=True)


@router.delete("/courses/{course_id}/alert")
async def turn_alert_off(course_id: UUID, user: CurrentUser, session: WriteSession) -> AlertOut:
    """Take the request back."""
    await alerts.turn_off(session, course_id, user.user_id)
    return AlertOut(on=False)
