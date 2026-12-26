"""A calendar address that stays up to date (#457).

Google Calendar, Apple Calendar and Outlook read it again every few hours, so a
lecture that moves also moves there. They can't log in: the address itself is
the key. It opens the timetable and nothing else, and only its hash is stored.
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import NotFoundError
from edurima.core.ids import new_id
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.deps import AppSettings, CurrentUser, enforce_rate_limit
from edurima.modules.auth.service import active_users, get_user_contact
from edurima.modules.auth.tokens import hash_token, new_opaque_token
from edurima.modules.cohorts import service
from edurima.modules.cohorts.ics import GroupLectures, build_calendar
from edurima.modules.cohorts.models import CalendarAddress
from edurima.modules.learning.service import list_user_cohorts

router = APIRouter(tags=["live sessions"])
# Groups whose lectures aren't planned yet, or won't happen.
HIDDEN = ("draft", "cancelled")


class CalendarAddressOut(BaseModel):
    """Whether the caller has an address; the address itself can't be shown again."""

    # Null: none.
    since: datetime | None


class NewCalendarAddressOut(BaseModel):
    """A new address, shown this once: its path on the API's own host."""

    path: str


async def _find(session: AsyncSession, user_id: UUID) -> CalendarAddress | None:
    """The caller's address."""
    return await session.scalar(
        select(CalendarAddress).where(
            CalendarAddress.tenant_id == current_tenant(), CalendarAddress.user_id == user_id
        )
    )


@router.get("/me/calendar-address")
async def my_calendar_address(user: CurrentUser, session: ReadSession) -> CalendarAddressOut:
    """Whether the caller has a calendar address, and since when."""
    row = await _find(session, user.user_id)
    return CalendarAddressOut(since=row.updated_at if row else None)


@router.post("/me/calendar-address", status_code=status.HTTP_201_CREATED)
async def make_calendar_address(
    user: CurrentUser, request: Request, session: WriteSession
) -> NewCalendarAddressOut:
    """Make a new address; the one before it stops at once."""
    await enforce_rate_limit(request, f"calendar-new:{user.user_id}", limit=20, window_seconds=3600)
    token = new_opaque_token()
    query = insert(CalendarAddress).values(
        id=new_id(), tenant_id=current_tenant(), user_id=user.user_id, token_hash=hash_token(token)
    )
    await session.execute(
        query.on_conflict_do_update(
            index_elements=["user_id"],
            set_={
                "token_hash": query.excluded.token_hash,
                "updated_at": query.excluded.updated_at,
            },
        )
    )
    return NewCalendarAddressOut(path=f"/calendar/{token}.ics")


@router.delete("/me/calendar-address", status_code=status.HTTP_204_NO_CONTENT)
async def stop_calendar_address(user: CurrentUser, session: WriteSession) -> None:
    """Stop the address."""
    await session.execute(
        delete(CalendarAddress).where(
            CalendarAddress.tenant_id == current_tenant(), CalendarAddress.user_id == user.user_id
        )
    )


@router.get("/calendar/{token}.ics", response_class=Response)
async def calendar_feed(
    token: Annotated[str, Path(min_length=20, max_length=100)],
    request: Request,
    session: ReadSession,
    settings: AppSettings,
) -> Response:
    """The timetable behind a private address: the person's groups as they are now.

    No login. An unknown address, a replaced one and a closed account all get 404.
    """
    key = hash_token(token)
    # Calendars come every few hours; this stops one that is stuck in a loop.
    await enforce_rate_limit(request, f"calendar:{key}", limit=60, window_seconds=3600)
    user_id = await session.scalar(
        select(CalendarAddress.user_id).where(
            CalendarAddress.tenant_id == current_tenant(), CalendarAddress.token_hash == key
        )
    )
    person = (
        await get_user_contact(session, user_id)
        if user_id and await active_users(session, {user_id})
        else None
    )
    if user_id is None or person is None:
        raise NotFoundError()

    # Asked again every time: a refund or another group shows at the next visit.
    # No ``Principal`` here, so an instructor's groups come from their assignments.
    ids = [
        *await list_user_cohorts(session, user_id),
        *await service.taught_cohort_ids(session, user_id),
    ]
    arabic = person.locale == "ar"
    groups = []
    for cohort_id in dict.fromkeys(ids):
        cohort = await service.get_cohort(session, cohort_id)
        if cohort.status not in HIDDEN:
            name = cohort.name_ar if arabic else cohort.name_en
            schedule = await service.get_schedule(session, cohort_id)
            groups.append(GroupLectures(name, schedule, arabic))
    body = build_calendar(
        name="محاضرات إديوريما" if arabic else "Edurima lectures",
        groups=groups,
        dashboard_url=f"{settings.web_base_url}/{person.locale}/dashboard",
        refresh=True,
    )
    return Response(
        body,
        media_type="text/calendar; charset=utf-8",
        headers={"Cache-Control": "private, no-store", "X-Robots-Tag": "noindex"},
    )
