"""An instructor's groups and how their students do in the exercises (#405).

Only the groups the instructor is assigned to (#255), and only the students in
them now. Everything else answers 404, so nobody can probe for other groups.
Admins can open any group.
"""

from datetime import date, datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession
from edurima.core.errors import NotFoundError
from edurima.modules.auth.deps import CurrentUser, Principal
from edurima.modules.catalog.service import CourseInfo, get_courses
from edurima.modules.cohorts.service import (
    CohortInfo,
    get_cohort,
    is_cohort_instructor,
    taught_cohort_ids,
)
from edurima.modules.exercises.results import ExerciseResultsOut, names_of, results_page
from edurima.modules.exercises.service import published_in, results_by
from edurima.modules.learning.service import list_cohort_enrollments

router = APIRouter(prefix="/instructor/groups", tags=["exercises"])


class TaughtGroupOut(BaseModel):
    """One group the instructor teaches."""

    id: UUID
    name_en: str
    name_ar: str
    course_title_en: str
    course_title_ar: str
    status: str
    starts_on: date
    timezone: str
    students: int
    exercises: int


class GroupStudentOut(BaseModel):
    """One student of the group over all its exercises."""

    user_id: UUID
    name: str
    tried: int
    solved: int
    # Null until the first try.
    last_at: datetime | None


class GroupExerciseOut(BaseModel):
    """One published exercise of the group's course."""

    id: UUID
    title_en: str
    title_ar: str
    # Opens with the lecture of this number; null: open from the start.
    after_lecture: int | None
    tried: int
    solved: int


class GroupResultsOut(TaughtGroupOut):
    """The page of one group."""

    student_rows: list[GroupStudentOut]
    exercise_rows: list[GroupExerciseOut]


class GroupExerciseResultsOut(ExerciseResultsOut):
    """One exercise in one group."""

    title_en: str
    title_ar: str
    group_name_en: str
    group_name_ar: str
    # Students who haven't tried it yet.
    waiting: list[str]


async def _students(session: AsyncSession, cohort_id: UUID) -> set[UUID]:
    """Who is in the group now; people who left or were refunded aren't."""
    rows = await list_cohort_enrollments(session, cohort_id)
    return {row.user_id for row in rows if row.status == "active"}


async def _group(
    session: AsyncSession, user: Principal, cohort_id: UUID
) -> tuple[CohortInfo, CourseInfo]:
    """The group and its course, if the caller teaches it."""
    teaches = user.role == "admin" or (
        user.role == "instructor" and await is_cohort_instructor(session, cohort_id, user.user_id)
    )
    if not teaches:
        raise NotFoundError("Group not found.")
    cohort = await get_cohort(session, cohort_id)
    return cohort, (await get_courses(session, {cohort.course_id}))[cohort.course_id]


def _out(cohort: CohortInfo, course: CourseInfo, students: int, exercises: int) -> TaughtGroupOut:
    """The group's card."""
    return TaughtGroupOut(
        id=cohort.id,
        name_en=cohort.name_en,
        name_ar=cohort.name_ar,
        course_title_en=course.title_en,
        course_title_ar=course.title_ar,
        status=cohort.status,
        starts_on=cohort.starts_on,
        timezone=cohort.timezone,
        students=students,
        exercises=exercises,
    )


@router.get("")
async def my_groups(user: CurrentUser, session: ReadSession) -> list[TaughtGroupOut]:
    """The groups the caller is assigned to, the newest first. Empty for a student."""
    if user.role not in ("instructor", "admin"):
        return []
    out = []
    # A handful of groups per instructor, so one by one is fine.
    for cohort_id in await taught_cohort_ids(session, user.user_id):
        cohort, course = await _group(session, user, cohort_id)
        students = await _students(session, cohort_id)
        exercises = await published_in(session, {course.id})
        out.append(_out(cohort, course, len(students), len(exercises)))
    return sorted(out, key=lambda g: g.starts_on, reverse=True)


@router.get("/{cohort_id}")
async def group_results(
    cohort_id: UUID, user: CurrentUser, session: ReadSession
) -> GroupResultsOut:
    """Each student and each exercise of the group, in numbers."""
    cohort, course = await _group(session, user, cohort_id)
    students = await _students(session, cohort_id)
    names = await names_of(session, students, young=course.audience == "young")
    exercises = await published_in(session, {course.id})
    results = await results_by(session, students, {e.id for e in exercises})
    solved = {key for key, r in results.items() if r.right == r.total}
    rows = []
    for user_id in students:
        mine = [r for (student, _), r in results.items() if student == user_id]
        rows.append(
            GroupStudentOut(
                user_id=user_id,
                name=names.get(user_id, ""),
                tried=len(mine),
                solved=sum(student == user_id for student, _ in solved),
                last_at=max((r.last_at for r in mine), default=None),
            )
        )
    return GroupResultsOut(
        **_out(cohort, course, len(students), len(exercises)).model_dump(),
        student_rows=sorted(rows, key=lambda s: s.name),
        exercise_rows=[
            GroupExerciseOut(
                id=e.id,
                title_en=e.title_en,
                title_ar=e.title_ar,
                after_lecture=e.after_lecture,
                tried=sum(exercise == e.id for _, exercise in results),
                solved=sum(exercise == e.id for _, exercise in solved),
            )
            for e in exercises
        ],
    )


@router.get("/{cohort_id}/exercises/{exercise_id}")
async def group_exercise_results(
    cohort_id: UUID, exercise_id: UUID, user: CurrentUser, session: ReadSession
) -> GroupExerciseResultsOut:
    """One exercise in this group: best tries, who hasn't tried, and the hard questions."""
    cohort, course = await _group(session, user, cohort_id)
    # Of this course and published, or it isn't found.
    exercise = next(
        (e for e in await published_in(session, {course.id}) if e.id == exercise_id), None
    )
    if exercise is None:
        raise NotFoundError("Exercise not found.")
    students = await _students(session, cohort_id)
    young = course.audience == "young"
    page = await results_page(session, exercise.id, only=students, young=young)
    waiting = students - {s.user_id for s in page.students}
    return GroupExerciseResultsOut(
        **page.model_dump(),
        title_en=exercise.title_en,
        title_ar=exercise.title_ar,
        group_name_en=cohort.name_en,
        group_name_ar=cohort.name_ar,
        waiting=sorted((await names_of(session, waiting, young=young)).values()),
    )
