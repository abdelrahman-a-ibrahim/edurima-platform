"""A guardian reads a child's progress, and chooses the weekly email (#378)."""

from uuid import UUID

from fastapi import APIRouter

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.auth import managed
from edurima.modules.auth.deps import AppSettings, CurrentUser
from edurima.modules.reports import service, weekly
from edurima.modules.reports.schemas import StudentReport, WeeklyEmailChoice

router = APIRouter(tags=["family"])


@router.get("/family/children/{child_id}/progress")
async def child_progress(
    child_id: UUID, user: CurrentUser, session: ReadSession, settings: AppSettings
) -> StudentReport:
    """Lectures, attendance, lessons, exercises and points of the caller's own child."""
    child = await managed.get_child(session, user.user_id, child_id, lock=False)
    return await service.report_of(session, settings, child.id, child.full_name)


@router.get("/family/weekly-email")
async def weekly_email(user: CurrentUser, session: ReadSession) -> WeeklyEmailChoice:
    """Whether the caller gets the weekly email about their children (yes by default)."""
    return WeeklyEmailChoice(wanted=await weekly.is_wanted(session, user.user_id))


@router.put("/family/weekly-email")
async def choose_weekly_email(
    body: WeeklyEmailChoice, user: CurrentUser, session: WriteSession
) -> WeeklyEmailChoice:
    """Switch the weekly email on or off."""
    await weekly.set_wanted(session, user.user_id, body.wanted)
    return body
