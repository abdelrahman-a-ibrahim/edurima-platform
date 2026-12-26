"""Personal data held by ``cohorts`` (#159): what they joined, wait for and say.

Export: every waitlist entry, lecture stay (#176) and answer about a lecture
(#437). Erase: leave any active waitlist first (a seat held for the student
moves on to the next person), then delete the history; attendance rows and
answers are deleted too.
Instructor assignments are staff data; staff accounts are not self-deleted.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.cohorts.models import (
    ACTIVE_WAITLIST_STATUSES,
    CalendarAddress,
    CourseAlert,
    LaunchAlert,
    SessionAttendance,
    SessionFeedback,
    WaitlistEntry,
)
from edurima.modules.cohorts.service import leave_waitlist

WAITLIST_FIELDS = ("cohort_id", "status", "created_at", "offered_at", "offer_expires_at")
ALERT_FIELDS = ("course_id", "created_at")
ATTENDANCE_FIELDS = ("session_id", "joined_at", "left_at")
FEEDBACK_FIELDS = ("session_id", "rating", "comment", "created_at", "updated_at")


async def _entries(session: AsyncSession, user_id: UUID) -> list[WaitlistEntry]:
    """The user's waitlist entries in this tenant, oldest first."""
    rows = await session.scalars(
        select(WaitlistEntry)
        .where(WaitlistEntry.tenant_id == current_tenant(), WaitlistEntry.user_id == user_id)
        .order_by(WaitlistEntry.created_at)
    )
    return list(rows)


@personal_data_exporter("waitlist")
async def export_waitlist(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every waitlist entry of the user."""
    return rows_to_json(await _entries(session, user_id), WAITLIST_FIELDS)


@personal_data_eraser("cohorts.waitlist")
async def erase_waitlist(session: AsyncSession, user_id: UUID) -> None:
    """Leave active waitlists (freeing held seats), then delete every entry."""
    for entry in await _entries(session, user_id):
        if entry.status in ACTIVE_WAITLIST_STATUSES:
            await leave_waitlist(session, entry.cohort_id, user_id)
    await session.execute(
        delete(WaitlistEntry).where(
            WaitlistEntry.tenant_id == current_tenant(), WaitlistEntry.user_id == user_id
        )
    )


@personal_data_exporter("attendance")
async def export_attendance(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every stay of the user in a live lecture room, oldest first (#176)."""
    rows = await session.scalars(
        select(SessionAttendance)
        .where(
            SessionAttendance.tenant_id == current_tenant(), SessionAttendance.user_id == user_id
        )
        .order_by(SessionAttendance.joined_at)
    )
    return rows_to_json(list(rows), ATTENDANCE_FIELDS)


@personal_data_eraser("cohorts.attendance")
async def erase_attendance(session: AsyncSession, user_id: UUID) -> None:
    """Delete every attendance row of the user."""
    await session.execute(
        delete(SessionAttendance).where(
            SessionAttendance.tenant_id == current_tenant(), SessionAttendance.user_id == user_id
        )
    )


@personal_data_exporter("lecture_feedback")
async def export_feedback(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """What the user said about lectures, oldest first (#437)."""
    rows = await session.scalars(
        select(SessionFeedback)
        .where(SessionFeedback.tenant_id == current_tenant(), SessionFeedback.user_id == user_id)
        .order_by(SessionFeedback.id)
    )
    return rows_to_json(list(rows), FEEDBACK_FIELDS)


@personal_data_eraser("cohorts.feedback")
async def erase_feedback(session: AsyncSession, user_id: UUID) -> None:
    """Delete every answer of the user: a comment can say who wrote it."""
    await session.execute(
        delete(SessionFeedback).where(
            SessionFeedback.tenant_id == current_tenant(), SessionFeedback.user_id == user_id
        )
    )


@personal_data_exporter("group_alerts")
async def export_alerts(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Courses the user wants to hear about when a group opens (#371)."""
    rows = await session.scalars(
        select(CourseAlert)
        .where(CourseAlert.tenant_id == current_tenant(), CourseAlert.user_id == user_id)
        .order_by(CourseAlert.id)
    )
    return rows_to_json(list(rows), ALERT_FIELDS)


@personal_data_eraser("cohorts.group_alerts")
async def erase_alerts(session: AsyncSession, user_id: UUID) -> None:
    """Forget every request."""
    await session.execute(
        delete(CourseAlert).where(
            CourseAlert.tenant_id == current_tenant(), CourseAlert.user_id == user_id
        )
    )


@personal_data_exporter("launch_alerts")
async def export_launch_alerts(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Products the user wants to hear about when they open (#454)."""
    rows = await session.scalars(
        select(LaunchAlert)
        .where(LaunchAlert.tenant_id == current_tenant(), LaunchAlert.user_id == user_id)
        .order_by(LaunchAlert.id)
    )
    return rows_to_json(list(rows), ("product", "created_at"))


@personal_data_eraser("cohorts.launch_alerts")
async def erase_launch_alerts(session: AsyncSession, user_id: UUID) -> None:
    """Forget every request."""
    await session.execute(
        delete(LaunchAlert).where(
            LaunchAlert.tenant_id == current_tenant(), LaunchAlert.user_id == user_id
        )
    )


@personal_data_exporter("calendar_address")
async def export_calendar_address(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """When the user made their calendar address (#457); the address itself isn't stored."""
    rows = await session.scalars(
        select(CalendarAddress).where(
            CalendarAddress.tenant_id == current_tenant(), CalendarAddress.user_id == user_id
        )
    )
    return rows_to_json(list(rows), ("created_at",))


@personal_data_eraser("cohorts.calendar_address")
async def erase_calendar_address(session: AsyncSession, user_id: UUID) -> None:
    """The address stops with the account."""
    await session.execute(
        delete(CalendarAddress).where(
            CalendarAddress.tenant_id == current_tenant(), CalendarAddress.user_id == user_id
        )
    )
