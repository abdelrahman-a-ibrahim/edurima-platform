"""The student's exercises: list, open one, send a try (#376)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.auth.deps import CurrentUser
from edurima.modules.exercises import service
from edurima.modules.exercises.models import ExerciseQuestion, QuestionKind
from edurima.modules.points.service import award

router = APIRouter(tags=["exercises"])

AnswerPart = Annotated[str, Field(max_length=300)]


class ExerciseOut(BaseModel):
    """One line in the student's list."""

    id: UUID
    course_id: UUID
    course_title_en: str
    course_title_ar: str
    lesson_id: UUID | None
    after_lecture: int | None
    title_en: str
    title_ar: str
    questions: int
    open: bool
    opens_at: datetime | None
    max_tries: int
    tries_used: int
    # Right answers in the best try; null before the first one.
    best: int | None
    finished: bool
    solved: bool


class OptionOut(BaseModel):
    """One option to choose or to put in order."""

    id: str
    text_en: str
    text_ar: str


class QuestionOut(BaseModel):
    """One question. The last three fields stay empty until the last try is over."""

    id: UUID
    kind: QuestionKind
    prompt_en: str
    prompt_ar: str
    code: str
    options: list[OptionOut]
    # From the student's last try.
    answer: list[str]
    right: bool | None
    accepted: list[str] | None
    explanation_en: str | None
    explanation_ar: str | None


class ExerciseDetailOut(ExerciseOut):
    """An open exercise with its questions."""

    items: list[QuestionOut]


class AttemptIn(BaseModel):
    """The answers by question: option ids, or one written answer."""

    answers: dict[UUID, Annotated[list[AnswerPart], Field(max_length=20)]] = Field(max_length=50)


def _summary(view: service.ExerciseView) -> ExerciseOut:
    e, progress = view.exercise, view.progress
    return ExerciseOut(
        id=e.id,
        course_id=e.course_id,
        course_title_en=view.course.title_en,
        course_title_ar=view.course.title_ar,
        lesson_id=e.lesson_id,
        after_lecture=e.after_lecture,
        title_en=e.title_en,
        title_ar=e.title_ar,
        questions=view.questions,
        open=view.open,
        opens_at=view.opens_at,
        max_tries=e.max_tries,
        tries_used=progress.used,
        best=progress.best.right_count if progress.best else None,
        finished=progress.finished,
        solved=progress.solved,
    )


def _options(q: ExerciseQuestion) -> list[OptionOut]:
    """The options as shown. Lines to put in order are sorted by their random ids."""
    options = list(q.options)
    if q.kind == "order":
        options.sort(key=lambda o: o["id"])
        # By chance the random order can be the right one: start one line later.
        if [o["id"] for o in options] == q.accepted:
            options = [*options[1:], options[0]]
    return [OptionOut(**o) for o in options]


async def _detail(session: ReadSession, view: service.ExerciseView) -> ExerciseDetailOut:
    """The questions, with the answers only when the student has no tries left."""
    last, finished = view.progress.last, view.progress.finished
    return ExerciseDetailOut(
        **_summary(view).model_dump(),
        items=[
            QuestionOut(
                id=q.id,
                kind=q.kind,
                prompt_en=q.prompt_en,
                prompt_ar=q.prompt_ar,
                code=q.code,
                options=_options(q),
                answer=last.answers.get(str(q.id), []) if last else [],
                right=last.results.get(str(q.id)) if last else None,
                accepted=q.accepted if finished else None,
                explanation_en=q.explanation_en if finished else None,
                explanation_ar=q.explanation_ar if finished else None,
            )
            for q in await service.questions_of(session, view.exercise.id)
        ],
    )


@router.get("/me/exercises")
async def my_exercises(user: CurrentUser, session: ReadSession) -> list[ExerciseOut]:
    """Exercises of the student's courses, closed ones included."""
    return [_summary(v) for v in await service.list_for_student(session, user.user_id)]


@router.get("/exercises/{exercise_id}")
async def open_exercise(
    exercise_id: UUID, user: CurrentUser, session: ReadSession
) -> ExerciseDetailOut:
    """One exercise with the last try. Someone else's course answers 404."""
    view = await service.get_for_student(session, exercise_id, user.user_id)
    return await _detail(session, view)


@router.post("/exercises/{exercise_id}/attempts")
async def send_attempt(
    exercise_id: UUID, body: AttemptIn, user: CurrentUser, session: WriteSession
) -> ExerciseDetailOut:
    """Mark a try: which questions are right, and the answers after the last one."""
    view = await service.get_for_student(session, exercise_id, user.user_id)
    view = await service.submit(session, view, user.user_id, body.answers)
    best = view.progress.best
    # Points come with the end of the exercise, for the best try (#377).
    if view.progress.finished and best is not None and best.total:
        share = best.right_count / best.total
        await award(session, user.user_id, "exercise", exercise_id, share=share)
    return await _detail(session, view)
