"""Endpoints for enrolled students and instructors.

Covers: my cohorts, schedule, join, calendar export, and instructor start/end.

Access to a cohort's sessions requires an active enrollment (or a staff role).
Unknown and forbidden cohorts both answer 404 so ids can't be probed.
"""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import BaseModel

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import NotFoundError, UnauthorizedError
from edurima.modules.auth.deps import AppSettings, CurrentUser, Principal
from edurima.modules.auth.service import get_user_contact
from edurima.modules.cohorts import live, service
from edurima.modules.cohorts.ics import build_calendar
from edurima.modules.learning.service import has_cohort_access, list_user_cohorts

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


class MyCohortOut(BaseModel):
    """A cohort on the student's dashboard."""

    id: UUID
    slug: str
    name_en: str
    name_ar: str
    status: str
    timezone: str
    sessions: list[SessionStatusOut]


class JoinOut(BaseModel):
    """Everything the web page needs to open the Jitsi room."""

    domain: str
    room: str
    jwt: str
    expires_at: datetime


async def _ensure_access(
    session: ReadSession | WriteSession, user: Principal, cohort_id: UUID
) -> None:
    """Allow staff and enrolled students; everyone else gets 404."""
    if user.role in live.STAFF_ROLES:
        return
    if not await has_cohort_access(session, user.user_id, cohort_id):
        raise NotFoundError("Cohort not found.")


async def _sessions_out(
    session: ReadSession, settings: AppSettings, cohort_id: UUID
) -> list[SessionStatusOut]:
    out = []
    for info in await service.get_schedule(session, cohort_id):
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
            )
        )
    return out


@router.get("/me/cohorts")
async def my_cohorts(
    user: CurrentUser, session: ReadSession, settings: AppSettings
) -> list[MyCohortOut]:
    """The student's cohorts with their full schedule and join status."""
    result = []
    for cohort_id in await list_user_cohorts(session, user.user_id):
        cohort = await service.get_cohort(session, cohort_id)
        result.append(
            MyCohortOut(
                id=cohort.id,
                slug=cohort.slug,
                name_en=cohort.name_en,
                name_ar=cohort.name_ar,
                status=cohort.status,
                timezone=cohort.timezone,
                sessions=await _sessions_out(session, settings, cohort.id),
            )
        )
    return result


@router.post("/sessions/{session_id}/join")
async def join_session(
    session_id: UUID, user: CurrentUser, session: ReadSession, settings: AppSettings
) -> JoinOut:
    """Issue a personal, short-lived Jitsi entry ticket (call again on every reconnect)."""
    record = await live.get_session(session, session_id)
    await _ensure_access(session, user, record.cohort_id)
    contact = await get_user_contact(session, user.user_id)
    if contact is None:
        raise UnauthorizedError()
    ticket = live.issue_join_ticket(
        settings,
        record,
        user_id=user.user_id,
        name=contact.full_name,
        email=contact.email,
        role=user.role,
    )
    return JoinOut(
        domain=ticket.domain, room=ticket.room, jwt=ticket.token, expires_at=ticket.expires_at
    )


@router.get("/me/cohorts/{cohort_id}/calendar.ics")
async def cohort_calendar(
    cohort_id: UUID, user: CurrentUser, session: ReadSession, settings: AppSettings
) -> Response:
    """Download the cohort schedule for Google Calendar, Outlook or Apple Calendar."""
    await _ensure_access(session, user, cohort_id)
    cohort = await service.get_cohort(session, cohort_id)
    sessions = [
        s for s in await service.get_schedule(session, cohort_id) if s.status != "cancelled"
    ]
    body = build_calendar(
        cohort_name=cohort.name_en,
        sessions=sessions,
        dashboard_url=f"{settings.web_base_url}/dashboard",
    )
    return Response(
        body,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{cohort.slug}.ics"'},
    )


@router.post("/instructor/sessions/{session_id}/start", status_code=204)
async def start_session(session_id: UUID, user: CurrentUser, session: WriteSession) -> None:
    """Instructor marks the session live."""
    live.ensure_staff(user.role)
    live.start_session(await live.get_session(session, session_id))


@router.post("/instructor/sessions/{session_id}/end", status_code=204)
async def end_session(session_id: UUID, user: CurrentUser, session: WriteSession) -> None:
    """Instructor ends the session; joining closes for everyone."""
    live.ensure_staff(user.role)
    live.end_session(await live.get_session(session, session_id))
