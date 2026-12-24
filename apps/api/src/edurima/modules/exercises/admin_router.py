"""Exercises in the admin panel (#376): write, publish, delete, see results. Admin only."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import record as audit
from edurima.modules.admin.service import snapshot
from edurima.modules.auth.deps import Principal, require_role
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.exercises import admin
from edurima.modules.exercises.models import Exercise, QuestionKind
from edurima.modules.exercises.service import questions_of

router = APIRouter(prefix="/admin", tags=["admin"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]
Title = Annotated[str, Field(min_length=1, max_length=160, pattern=r"\S")]
Prompt = Annotated[str, Field(min_length=1, max_length=2000, pattern=r"\S")]


class AdminOption(BaseModel):
    """An option; for ``order`` the list itself is the right order."""

    id: str | None = Field(default=None, pattern=r"^[0-9a-f]{8}$")
    text_en: str = Field(min_length=1, max_length=300, pattern=r"\S")
    # Empty: the same as the English text (code, numbers).
    text_ar: str = Field(default="", max_length=300)
    right: bool = False


class AdminQuestion(BaseModel):
    """A question with its answer: only admins ever receive this."""

    id: UUID | None = None
    kind: QuestionKind
    prompt_en: Prompt
    prompt_ar: Prompt
    code: str = Field(default="", max_length=4000)
    options: list[AdminOption] = Field(default=[], max_length=10)
    # number: one number. text: every spelling that counts.
    accepted: list[Annotated[str, Field(max_length=300)]] = Field(default=[], max_length=10)
    tolerance: float = Field(default=0, ge=0, le=1_000_000)
    explanation_en: str = Field(default="", max_length=2000)
    explanation_ar: str = Field(default="", max_length=2000)


class AdminExerciseIn(BaseModel):
    """The whole exercise, as the form holds it."""

    title_en: Title
    title_ar: Title
    lesson_id: UUID | None = None
    after_lecture: int | None = Field(default=None, ge=1, le=200)
    max_tries: int = Field(default=3, ge=1, le=10)
    published: bool = False
    questions: list[AdminQuestion] = Field(default=[], max_length=50)

    @model_validator(mode="after")
    def _one_place(self) -> "AdminExerciseIn":
        """It opens with a lesson or with a lecture, not both."""
        if self.lesson_id is not None and self.after_lecture is not None:
            raise ValueError("Choose a lesson or a lecture, not both.")
        return self


class AdminExerciseOut(AdminExerciseIn):
    """An exercise with its answers and how many students tried it."""

    id: UUID
    course_id: UUID
    tried: int
    solved: int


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


async def _out(session: AsyncSession, exercises: list[Exercise]) -> list[AdminExerciseOut]:
    """Exercises with questions and counts."""
    counts = await admin.counts_of(session, {e.id for e in exercises})
    out = []
    for e in exercises:
        questions = [
            AdminQuestion(
                id=q.id,
                kind=q.kind,
                prompt_en=q.prompt_en,
                prompt_ar=q.prompt_ar,
                code=q.code,
                options=[AdminOption(**o, right=o["id"] in q.accepted) for o in q.options],
                accepted=[] if q.options else q.accepted,
                tolerance=q.tolerance,
                explanation_en=q.explanation_en,
                explanation_ar=q.explanation_ar,
            )
            for q in await questions_of(session, e.id)
        ]
        count = counts.get(e.id, admin.Counts())
        out.append(
            AdminExerciseOut(
                id=e.id,
                course_id=e.course_id,
                title_en=e.title_en,
                title_ar=e.title_ar,
                lesson_id=e.lesson_id,
                after_lecture=e.after_lecture,
                max_tries=e.max_tries,
                published=e.published,
                questions=questions,
                tried=count.tried,
                solved=count.solved,
            )
        )
    return out


@router.get("/courses/{course_id}/exercises")
async def admin_exercises(
    course_id: UUID, _: AdminUser, session: ReadSession
) -> list[AdminExerciseOut]:
    """Every exercise of a course, drafts included."""
    return await _out(session, await admin.list_exercises(session, course_id))


@router.post("/courses/{course_id}/exercises", status_code=status.HTTP_201_CREATED)
async def admin_add_exercise(
    course_id: UUID,
    body: AdminExerciseIn,
    user: AdminUser,
    request: Request,
    session: WriteSession,
) -> AdminExerciseOut:
    """Write a new exercise; audited."""
    values = body.model_dump()
    questions = values.pop("questions")
    exercise = await admin.save_exercise(session, course_id, values, questions)
    await audit(
        session,
        request,
        user,
        action="exercise.create",
        target_type="exercise",
        target_id=exercise.id,
        after={
            "course_id": str(course_id),
            "questions": len(questions),
            **snapshot(exercise, admin.EXERCISE_FIELDS),
        },
    )
    return (await _out(session, [exercise]))[0]


@router.put("/exercises/{exercise_id}")
async def admin_save_exercise(
    exercise_id: UUID,
    body: AdminExerciseIn,
    user: AdminUser,
    request: Request,
    session: WriteSession,
) -> AdminExerciseOut:
    """Replace the exercise and its questions; audited."""
    exercise = await admin.get_exercise(session, exercise_id)
    before = snapshot(exercise, admin.EXERCISE_FIELDS)
    values = body.model_dump()
    questions = values.pop("questions")
    await admin.save_exercise(session, exercise.course_id, values, questions, exercise)
    await audit(
        session,
        request,
        user,
        action="exercise.update",
        target_type="exercise",
        target_id=exercise.id,
        before=before,
        after={"questions": len(questions), **snapshot(exercise, admin.EXERCISE_FIELDS)},
    )
    return (await _out(session, [exercise]))[0]


@router.delete("/exercises/{exercise_id}", status_code=status.HTTP_204_NO_CONTENT)
async def admin_delete_exercise(
    exercise_id: UUID, user: AdminUser, request: Request, session: WriteSession
) -> None:
    """Delete an exercise nobody has tried; audited."""
    exercise = await admin.get_exercise(session, exercise_id)
    await audit(
        session,
        request,
        user,
        action="exercise.delete",
        target_type="exercise",
        target_id=exercise.id,
        before={"course_id": str(exercise.course_id), "title_en": exercise.title_en},
    )
    await admin.delete_exercise(session, exercise)


@router.get("/exercises/{exercise_id}/results")
async def admin_exercise_results(
    exercise_id: UUID, _: AdminUser, session: ReadSession
) -> ExerciseResultsOut:
    """Each student's best try, and which questions are hard."""
    exercise = await admin.get_exercise(session, exercise_id)
    results = await admin.results_of(session, exercise.id)
    contacts = await get_user_contacts(session, set(results))
    students = []
    for user_id, progress in results.items():
        best, last = progress.best, progress.last
        if best is None or last is None:
            continue
        students.append(
            StudentResultOut(
                user_id=user_id,
                name=contacts[user_id].full_name if user_id in contacts else "",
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
            for q in await questions_of(session, exercise.id)
        ],
    )
