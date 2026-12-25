"""What students think of a lecture (#437).

A student who was in the lecture rates it from 1 to 5, with a few words if they
like, and can change the answer until a week after the lecture.

Students must be able to say what they think, so the instructor never learns who
wrote what: no names, no times, no rating next to a comment, comments in an order
that says nothing, and nothing at all before three answers. Admins see names, to
help the person who had a problem.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import and_, exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import ConflictError, ForbiddenError
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.deps import AppSettings, CurrentUser, Principal, require_role
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.cohorts import live
from edurima.modules.cohorts.access import ensure_access, ensure_teaches, teaches
from edurima.modules.cohorts.models import CohortSession, SessionAttendance, SessionFeedback

router = APIRouter(tags=["live sessions"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]

# How long after a lecture students can answer and change their answer.
OPEN_FOR = timedelta(days=7)
# With fewer answers an instructor could guess whose they are.
MIN_ANSWERS = 3


class FeedbackIn(BaseModel):
    """The student's answer; sending it again replaces it."""

    rating: int = Field(ge=1, le=5)
    comment: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=1000, pattern=r"^[^\x00]*$")
    ] = ""


class MyFeedbackOut(BaseModel):
    """The caller's answer for a lecture they were in."""

    # They can still answer or change it, until this moment.
    open: bool
    until: datetime
    # Null and empty: no answer yet.
    rating: int | None
    comment: str


class LectureFeedbackOut(BaseModel):
    """One lecture for its instructor: never who said what."""

    session_id: UUID
    answers: int
    # Null and empty until ``needed`` students answered.
    needed: int
    average: float | None
    comments: list[str]


class AdminFeedbackOut(BaseModel):
    """One answer with its name, for admins."""

    user_id: UUID
    name: str
    rating: int
    comment: str
    updated_at: datetime


@dataclass(frozen=True)
class _Window:
    """When a lecture takes answers."""

    over: bool
    until: datetime

    @property
    def open(self) -> bool:
        """Answers are taken now."""
        return self.over and datetime.now(UTC) < self.until


def _window(lecture: CohortSession, settings: Settings) -> _Window:
    """From the end of the lecture until a week after it."""
    planned = lecture.starts_at + timedelta(minutes=lecture.duration_minutes)
    over = live.join_window(lecture, settings).reason == "ended"
    return _Window(over, (lecture.ended_at or planned) + OPEN_FOR)


async def my_feedback(
    session: AsyncSession, settings: Settings, user_id: UUID, session_ids: Sequence[UUID]
) -> dict[UUID, MyFeedbackOut]:
    """The student's answers, and the lectures that still wait for one, in one query.

    Lectures they weren't in are missing, and so are old ones without an answer.
    """
    rows = await session.execute(
        select(CohortSession, SessionFeedback)
        .outerjoin(
            SessionFeedback,
            and_(
                SessionFeedback.session_id == CohortSession.id, SessionFeedback.user_id == user_id
            ),
        )
        .where(
            CohortSession.tenant_id == current_tenant(),
            CohortSession.id.in_(session_ids),
            exists().where(
                SessionAttendance.tenant_id == current_tenant(),
                SessionAttendance.session_id == CohortSession.id,
                SessionAttendance.user_id == user_id,
            ),
        )
    )
    out = {}
    for lecture, answer in rows:
        window = _window(lecture, settings)
        if window.open or answer is not None:
            out[lecture.id] = MyFeedbackOut(
                open=window.open,
                until=window.until,
                rating=answer.rating if answer else None,
                comment=answer.comment if answer else "",
            )
    return out


@router.put("/sessions/{session_id}/feedback")
async def give_feedback(
    session_id: UUID,
    body: FeedbackIn,
    user: CurrentUser,
    session: WriteSession,
    settings: AppSettings,
) -> MyFeedbackOut:
    """Rate a lecture the caller was in, or change the answer, within a week of it."""
    lecture = await live.get_session(session, session_id)
    await ensure_access(session, user, lecture.cohort_id)
    there = await session.scalar(
        select(SessionAttendance.id)
        .where(
            SessionAttendance.tenant_id == current_tenant(),
            SessionAttendance.session_id == session_id,
            SessionAttendance.user_id == user.user_id,
        )
        .limit(1)
    )
    # Whoever teaches the group was in the room too, but not as a student.
    if there is None or await teaches(session, user, lecture.cohort_id):
        raise ForbiddenError("Only students who were in the lecture.", reason="not_attended")
    window = _window(lecture, settings)
    if not window.over:
        raise ConflictError("The lecture isn't over yet.", reason="feedback_early")
    if not window.open:
        raise ConflictError("A week has passed since the lecture.", reason="feedback_closed")
    # One answer per student, whatever arrives twice.
    query = insert(SessionFeedback).values(
        tenant_id=current_tenant(),
        session_id=session_id,
        user_id=user.user_id,
        rating=body.rating,
        comment=body.comment,
    )
    await session.execute(
        query.on_conflict_do_update(
            index_elements=["session_id", "user_id"],
            set_={"rating": body.rating, "comment": body.comment, "updated_at": func.now()},
        )
    )
    return MyFeedbackOut(open=True, until=window.until, rating=body.rating, comment=body.comment)


def _shuffled(comments: Sequence[str]) -> list[str]:
    """The same order every time, with no link to who came first."""
    return sorted(comments, key=lambda text: sha256(text.encode()).digest())


@router.get("/cohorts/{cohort_id}/feedback")
async def group_feedback(
    cohort_id: UUID, user: CurrentUser, session: ReadSession
) -> list[LectureFeedbackOut]:
    """Averages and comments of the group's lectures, without names (its staff only)."""
    await ensure_teaches(session, user, cohort_id)
    rows = await session.execute(
        select(SessionFeedback.session_id, SessionFeedback.rating, SessionFeedback.comment)
        .join(CohortSession, CohortSession.id == SessionFeedback.session_id)
        .where(SessionFeedback.tenant_id == current_tenant(), CohortSession.cohort_id == cohort_id)
        .order_by(CohortSession.position)
    )
    answers: dict[UUID, list[tuple[int, str]]] = {}
    for session_id, rating, comment in rows:
        answers.setdefault(session_id, []).append((rating, comment))
    out = []
    for session_id, given in answers.items():
        enough = len(given) >= MIN_ANSWERS
        out.append(
            LectureFeedbackOut(
                session_id=session_id,
                answers=len(given),
                needed=MIN_ANSWERS,
                average=round(sum(r for r, _ in given) / len(given), 1) if enough else None,
                comments=_shuffled([text for _, text in given if text]) if enough else [],
            )
        )
    return out


@router.get("/admin/sessions/{session_id}/feedback")
async def admin_session_feedback(
    session_id: UUID, admin: AdminUser, session: ReadSession
) -> list[AdminFeedbackOut]:
    """Every answer with its name, the lowest rating first. Admin only."""
    lecture = await live.get_session(session, session_id)
    rows = list(
        await session.scalars(
            select(SessionFeedback)
            .where(
                SessionFeedback.tenant_id == current_tenant(),
                SessionFeedback.session_id == lecture.id,
            )
            .order_by(SessionFeedback.rating, SessionFeedback.id)
        )
    )
    people = await get_user_contacts(session, {row.user_id for row in rows})
    return [
        AdminFeedbackOut(
            user_id=row.user_id,
            name=people[row.user_id].full_name if row.user_id in people else "",
            rating=row.rating,
            comment=row.comment,
            updated_at=row.updated_at,
        )
        for row in rows
    ]
