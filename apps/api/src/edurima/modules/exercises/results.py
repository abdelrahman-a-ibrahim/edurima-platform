"""How students did in one exercise: each one's best try, and the hard questions.

Admins read it for everybody (#376), instructors for one of their groups (#405).
"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.names import short_name
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.exercises import admin
from edurima.modules.exercises.service import questions_of


class StudentResultOut(BaseModel):
    """One student's tries."""

    user_id: UUID
    name: str
    tries: int
    best: int
    total: int
    solved: bool
    last_at: datetime


class QuestionResultOut(BaseModel):
    """How many students had a question right in their first try."""

    question_id: UUID
    prompt_en: str
    prompt_ar: str
    right_first: int


class ExerciseResultsOut(BaseModel):
    """The results page of one exercise."""

    students: list[StudentResultOut]
    questions: list[QuestionResultOut]


async def names_of(session: AsyncSession, user_ids: set[UUID], *, young: bool) -> dict[UUID, str]:
    """Students' names; for ages 9 to 17 the short one, as in their live room (#375)."""
    contacts = await get_user_contacts(session, user_ids)
    return {i: short_name(c.full_name) if young else c.full_name for i, c in contacts.items()}


async def results_page(
    session: AsyncSession, exercise_id: UUID, *, only: set[UUID] | None = None, young: bool = False
) -> ExerciseResultsOut:
    """Results of everybody, or of the students in ``only``."""
    results = await admin.results_of(session, exercise_id)
    if only is not None:
        results = {user_id: p for user_id, p in results.items() if user_id in only}
    names = await names_of(session, set(results), young=young)
    students = []
    for user_id, progress in results.items():
        best, last = progress.best, progress.last
        if best is None or last is None:
            continue
        students.append(
            StudentResultOut(
                user_id=user_id,
                name=names.get(user_id, ""),
                tries=progress.used,
                best=best.right_count,
                total=best.total,
                solved=progress.solved,
                last_at=last.created_at,
            )
        )
    firsts = [progress.attempts[0] for progress in results.values()]
    return ExerciseResultsOut(
        students=sorted(students, key=lambda s: s.name),
        questions=[
            QuestionResultOut(
                question_id=q.id,
                prompt_en=q.prompt_en,
                prompt_ar=q.prompt_ar,
                right_first=sum(a.results.get(str(q.id), False) for a in firsts),
            )
            for q in await questions_of(session, exercise_id)
        ],
    )
