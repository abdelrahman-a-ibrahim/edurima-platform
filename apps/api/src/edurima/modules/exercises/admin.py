"""Writing exercises, and how students did (#376). Used by ``admin_router``."""

import secrets
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import BadRequestError, ConflictError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.catalog.service import get_courses
from edurima.modules.exercises.marking import to_number
from edurima.modules.exercises.models import Exercise, ExerciseAttempt, ExerciseQuestion
from edurima.modules.exercises.service import Progress, questions_of
from edurima.modules.learning.lessons import list_lessons

# Fields a request may set on the exercise itself.
EXERCISE_FIELDS = (
    "title_en",
    "title_ar",
    "lesson_id",
    "after_lecture",
    "max_tries",
    "published",
)


@dataclass(frozen=True)
class Counts:
    """How many students tried an exercise, and how many solved it."""

    tried: int = 0
    solved: int = 0


async def get_exercise(session: AsyncSession, exercise_id: UUID) -> Exercise:
    """The exercise, or NotFoundError."""
    row = await session.scalar(
        select(Exercise).where(Exercise.tenant_id == current_tenant(), Exercise.id == exercise_id)
    )
    if row is None:
        raise NotFoundError("Exercise not found.")
    return row


async def list_exercises(session: AsyncSession, course_id: UUID) -> list[Exercise]:
    """Every exercise of the course, drafts included."""
    rows = await session.scalars(
        select(Exercise)
        .where(Exercise.tenant_id == current_tenant(), Exercise.course_id == course_id)
        .order_by(Exercise.after_lecture.nulls_last(), Exercise.id)
    )
    return list(rows)


async def counts_of(session: AsyncSession, exercise_ids: set[UUID]) -> dict[UUID, Counts]:
    """Students who tried and solved each exercise; exercises without any are missing."""
    solved = case((ExerciseAttempt.right_count == ExerciseAttempt.total, ExerciseAttempt.user_id))
    rows = await session.execute(
        select(
            ExerciseAttempt.exercise_id,
            func.count(ExerciseAttempt.user_id.distinct()),
            func.count(solved.distinct()),
        )
        .where(
            ExerciseAttempt.tenant_id == current_tenant(),
            ExerciseAttempt.exercise_id.in_(exercise_ids),
        )
        .group_by(ExerciseAttempt.exercise_id)
    )
    return {exercise_id: Counts(tried, solved) for exercise_id, tried, solved in rows}


async def _check_place(session: AsyncSession, course_id: UUID, values: dict[str, Any]) -> None:
    """A lesson must belong to the course; lectures exist only in live courses."""
    course = (await get_courses(session, {course_id})).get(course_id)
    if course is None:
        raise NotFoundError("Course not found.")
    lesson_id = values["lesson_id"]
    if lesson_id is not None and lesson_id not in {
        lesson.id for lesson in await list_lessons(session, course_id)
    }:
        raise NotFoundError("Lesson not found.")
    if values["after_lecture"] is not None and course.kind == "recorded":
        raise ConflictError("A recorded course has no lectures.", reason="no_lectures")


def _answer(question: dict[str, Any]) -> tuple[list[dict[str, str]], list[str]]:
    """Turn the form's options and answers into what is stored.

    Raises:
        BadRequestError: The question can't be answered as written.
    """
    kind, options = question["kind"], question["options"]
    if kind in ("number", "text"):
        accepted = [text.strip() for text in question["accepted"] if text.strip()]
        if not accepted:
            raise BadRequestError("Write the right answer.", reason="no_right_answer")
        if kind == "number" and (len(accepted) != 1 or to_number(accepted[0]) is None):
            raise BadRequestError("The right answer must be a number.", reason="not_a_number")
        return [], accepted

    if len(options) < 2:
        raise BadRequestError("Write at least two options.", reason="too_few_options")
    # Random ids carry no hint. Options that were saved before keep theirs, so a
    # student's last try still points at them.
    stored = [
        {
            "id": option["id"] or secrets.token_hex(4),
            "text_en": option["text_en"],
            "text_ar": option["text_ar"] or option["text_en"],
        }
        for option in options
    ]
    if len({o["id"] for o in stored}) != len(stored):
        raise BadRequestError("Two options have the same id.", reason="too_few_options")
    if kind == "order":
        return stored, [o["id"] for o in stored]
    right = [s["id"] for s, option in zip(stored, options, strict=True) if option["right"]]
    if not right or (kind == "one" and len(right) != 1):
        raise BadRequestError("Mark the right answer.", reason="no_right_answer")
    return stored, right


async def save_exercise(
    session: AsyncSession,
    course_id: UUID,
    values: dict[str, Any],
    questions: list[dict[str, Any]],
    exercise: Exercise | None = None,
) -> Exercise:
    """Create an exercise, or replace all of ``exercise`` with what the form holds.

    Tries that students already sent stay as they were marked.
    """
    await _check_place(session, course_id, values)
    if values["published"] and not questions:
        raise ConflictError("Add a question before publishing.", reason="no_questions")
    if exercise is None:
        exercise = Exercise(tenant_id=current_tenant(), course_id=course_id)
        session.add(exercise)
    for name in EXERCISE_FIELDS:
        setattr(exercise, name, values[name])
    await session.flush()

    # Keep the rows whose id came back, add the new ones, drop the rest.
    existing = {q.id: q for q in await questions_of(session, exercise.id)}
    for position, question in enumerate(questions, start=1):
        options, accepted = _answer(question)
        row = existing.pop(question["id"], None) if question["id"] else None
        if row is None:
            row = ExerciseQuestion(tenant_id=current_tenant(), exercise_id=exercise.id)
            session.add(row)
        row.position, row.options, row.accepted = position, options, accepted
        for name in ("kind", "prompt_en", "prompt_ar", "code", "tolerance"):
            setattr(row, name, question[name])
        row.explanation_en = question["explanation_en"]
        row.explanation_ar = question["explanation_ar"]
    for row in existing.values():
        await session.delete(row)
    await session.flush()
    return exercise


async def delete_exercise(session: AsyncSession, exercise: Exercise) -> None:
    """Delete it with its questions.

    Raises:
        ConflictError: Students have tried it; unpublish it instead.
    """
    if (await counts_of(session, {exercise.id})).get(exercise.id):
        raise ConflictError("Students have tried this exercise.", reason="exercise_tried")
    await session.delete(exercise)
    await session.flush()


async def results_of(session: AsyncSession, exercise_id: UUID) -> dict[UUID, Progress]:
    """Every student's tries at one exercise, by student."""
    rows = await session.scalars(
        select(ExerciseAttempt)
        .where(
            ExerciseAttempt.tenant_id == current_tenant(),
            ExerciseAttempt.exercise_id == exercise_id,
        )
        .order_by(ExerciseAttempt.user_id, ExerciseAttempt.number)
    )
    found: dict[UUID, Progress] = {}
    for row in rows:
        found.setdefault(row.user_id, Progress([])).attempts.append(row)
    return found
