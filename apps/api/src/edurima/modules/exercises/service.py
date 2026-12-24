"""What a student may open, and their tries (#376).

The rule that matters: the right answers and explanations leave the server only
after the student's last try (``Progress.finished``).
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import BadRequestError, ConflictError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.catalog.service import CourseInfo, get_courses
from edurima.modules.cohorts.service import SessionInfo, courses_of, get_schedule
from edurima.modules.exercises.marking import is_right
from edurima.modules.exercises.models import Exercise, ExerciseAttempt, ExerciseQuestion
from edurima.modules.learning.lessons import is_released, list_lessons
from edurima.modules.learning.service import list_user_cohorts, list_user_courses


@dataclass(frozen=True)
class Progress:
    """One student's tries at one exercise."""

    attempts: list[ExerciseAttempt] = field(default_factory=list)

    @property
    def used(self) -> int:
        """How many tries are gone."""
        return len(self.attempts)

    @property
    def best(self) -> ExerciseAttempt | None:
        """The try with the most right answers."""
        return max(self.attempts, key=lambda a: a.right_count, default=None)

    @property
    def last(self) -> ExerciseAttempt | None:
        """The most recent try."""
        return self.attempts[-1] if self.attempts else None

    @property
    def finished(self) -> bool:
        """Nothing left to try, so the answers are open."""
        return any(a.closed for a in self.attempts)

    @property
    def solved(self) -> bool:
        """Every question right in one try."""
        return any(a.right_count == a.total for a in self.attempts)


@dataclass(frozen=True)
class ExerciseView:
    """An exercise as its student sees it in a list."""

    exercise: Exercise
    course: CourseInfo
    questions: int
    open: bool
    # When a closed one opens, if we know.
    opens_at: datetime | None
    progress: Progress


def _lecture_state(
    number: int, schedules: list[list[SessionInfo]], now: datetime
) -> tuple[bool, datetime | None]:
    """Whether lecture ``number`` has started in one of the student's groups.

    A cancelled lecture doesn't keep its exercise closed: the next one opens it.
    """
    coming = []
    for schedule in schedules:
        for s in schedule:
            if s.position < number or s.status == "cancelled":
                continue
            if s.starts_at <= now or s.status in ("live", "ended"):
                return True, None
            coming.append(s.starts_at)
    return False, min(coming, default=None)


async def questions_of(session: AsyncSession, exercise_id: UUID) -> list[ExerciseQuestion]:
    """The questions in order."""
    rows = await session.scalars(
        select(ExerciseQuestion)
        .where(
            ExerciseQuestion.tenant_id == current_tenant(),
            ExerciseQuestion.exercise_id == exercise_id,
        )
        .order_by(ExerciseQuestion.position)
    )
    return list(rows)


async def progress_of(
    session: AsyncSession, user_id: UUID, exercise_ids: set[UUID]
) -> dict[UUID, Progress]:
    """The student's tries by exercise; exercises without any are missing."""
    rows = await session.scalars(
        select(ExerciseAttempt)
        .where(
            ExerciseAttempt.tenant_id == current_tenant(),
            ExerciseAttempt.user_id == user_id,
            ExerciseAttempt.exercise_id.in_(exercise_ids),
        )
        .order_by(ExerciseAttempt.number)
    )
    found: dict[UUID, Progress] = {}
    for row in rows:
        found.setdefault(row.exercise_id, Progress([])).attempts.append(row)
    return found


@dataclass(frozen=True)
class Result:
    """How one student did in one exercise: their best try (#384)."""

    right: int
    total: int
    tries: int
    last_at: datetime


async def published_in(session: AsyncSession, course_ids: set[UUID]) -> list[Exercise]:
    """The published exercises of these courses, in the order they open."""
    rows = await session.scalars(
        select(Exercise)
        .where(
            Exercise.tenant_id == current_tenant(),
            Exercise.course_id.in_(course_ids),
            Exercise.published.is_(True),
        )
        .order_by(Exercise.after_lecture.nulls_last(), Exercise.id)
    )
    return list(rows)


async def results_by(
    session: AsyncSession, user_ids: set[UUID], exercise_ids: set[UUID]
) -> dict[tuple[UUID, UUID], Result]:
    """(student, exercise): their best try. Exercises they never tried are missing."""
    # Without the answers themselves, which can be long.
    rows = await session.execute(
        select(
            ExerciseAttempt.user_id,
            ExerciseAttempt.exercise_id,
            ExerciseAttempt.right_count,
            ExerciseAttempt.total,
            ExerciseAttempt.created_at,
        )
        .where(
            ExerciseAttempt.tenant_id == current_tenant(),
            ExerciseAttempt.user_id.in_(user_ids),
            ExerciseAttempt.exercise_id.in_(exercise_ids),
        )
        .order_by(ExerciseAttempt.number)
    )
    found: dict[tuple[UUID, UUID], Result] = {}
    for user_id, exercise_id, right, total, at in rows:
        old = found.get((user_id, exercise_id))
        if old is None:
            found[user_id, exercise_id] = Result(right, total, 1, at)
        else:
            best = max((old.right, old.total), (right, total), key=lambda x: x[0])
            found[user_id, exercise_id] = Result(*best, old.tries + 1, at)
    return found


async def list_for_student(session: AsyncSession, user_id: UUID) -> list[ExerciseView]:
    """Every published exercise of the student's courses, in the order they open."""
    tenant, now = current_tenant(), datetime.now(UTC)
    cohorts = await courses_of(session, set(await list_user_cohorts(session, user_id)))
    owned = set(await list_user_courses(session, user_id))
    course_ids = owned | set(cohorts.values())
    exercises = await published_in(session, course_ids)
    if not exercises:
        return []

    # Only what these exercises depend on: schedules of live groups, lesson dates.
    with_exercises = {e.course_id for e in exercises}
    schedules: dict[UUID, list[list[SessionInfo]]] = {}
    for cohort_id, course_id in cohorts.items():
        if course_id in with_exercises:
            schedules.setdefault(course_id, []).append(await get_schedule(session, cohort_id))
    lessons = {
        lesson.id: lesson
        for course_id in {e.course_id for e in exercises if e.lesson_id}
        for lesson in await list_lessons(session, course_id)
    }
    courses = await get_courses(session, with_exercises)
    ids = {e.id for e in exercises}
    progress = await progress_of(session, user_id, ids)
    counts = {
        exercise_id: count
        for exercise_id, count in await session.execute(
            select(ExerciseQuestion.exercise_id, func.count())
            .where(ExerciseQuestion.tenant_id == tenant, ExerciseQuestion.exercise_id.in_(ids))
            .group_by(ExerciseQuestion.exercise_id)
        )
    }

    views = []
    for e in exercises:
        is_open, opens_at = True, None
        # Without a group of ours there are no lectures to wait for: a school's own
        # teacher gives the lessons, and says when to do which exercise (#383).
        if e.after_lecture is not None and e.course_id in schedules:
            is_open, opens_at = _lecture_state(e.after_lecture, schedules[e.course_id], now)
        elif e.lesson_id is not None:
            lesson = lessons[e.lesson_id]
            is_open, opens_at = is_released(lesson, now), lesson.release_at
        views.append(
            ExerciseView(
                exercise=e,
                course=courses[e.course_id],
                questions=counts.get(e.id, 0),
                open=is_open,
                opens_at=None if is_open else opens_at,
                progress=progress.get(e.id, Progress([])),
            )
        )
    return views


async def get_for_student(session: AsyncSession, exercise_id: UUID, user_id: UUID) -> ExerciseView:
    """One exercise the student may answer now.

    Raises:
        NotFoundError: It doesn't exist, isn't published or isn't in their courses.
        ConflictError: It is theirs, but not open yet.
    """
    views = await list_for_student(session, user_id)
    view = next((v for v in views if v.exercise.id == exercise_id), None)
    if view is None:
        raise NotFoundError("Exercise not found.")
    if not view.open:
        raise ConflictError("This exercise isn't open yet.", reason="exercise_closed")
    return view


async def submit(
    session: AsyncSession, view: ExerciseView, user_id: UUID, answers: dict[UUID, list[str]]
) -> ExerciseView:
    """Mark one try and return the exercise with it.

    Raises:
        BadRequestError: An answer to a question that isn't in this exercise.
        ConflictError: No tries are left, or two tries arrived together.
    """
    exercise, before = view.exercise, view.progress
    if before.finished or before.used >= exercise.max_tries:
        raise ConflictError("No tries are left.", reason="no_tries_left")
    questions = await questions_of(session, exercise.id)
    if unknown := answers.keys() - {q.id for q in questions}:
        raise BadRequestError("Unknown question.", question_id=str(min(unknown)))

    results = {str(q.id): is_right(q, answers.get(q.id, [])) for q in questions}
    right = sum(results.values())
    number = before.used + 1
    attempt = ExerciseAttempt(
        tenant_id=current_tenant(),
        exercise_id=exercise.id,
        user_id=user_id,
        number=number,
        answers={str(q.id): answers.get(q.id, []) for q in questions},
        results=results,
        right_count=right,
        total=len(questions),
        closed=right == len(questions) or number >= exercise.max_tries,
    )
    try:
        async with session.begin_nested():
            session.add(attempt)
            await session.flush()
    except IntegrityError as error:
        raise ConflictError("Two tries arrived together.", reason="try_again") from error
    return ExerciseView(
        exercise=exercise,
        course=view.course,
        questions=view.questions,
        open=True,
        opens_at=None,
        progress=Progress([*before.attempts, attempt]),
    )
