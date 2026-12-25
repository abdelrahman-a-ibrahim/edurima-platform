"""One student's progress, collected from the modules that own it (#378).

This module owns no learning data: attendance is in ``cohorts``, lessons in
``learning``, tries in ``exercises`` and points in ``points``. It only reads,
and always for one student at a time. **The caller checks who may read it.**
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import NotFoundError
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts.attendance import StudentLecture, lectures_of
from edurima.modules.cohorts.service import get_cohort
from edurima.modules.exercises.service import list_for_student
from edurima.modules.learning.progress import my_courses
from edurima.modules.learning.service import list_user_cohorts
from edurima.modules.points import service as points
from edurima.modules.reports.schemas import (
    ExerciseReport,
    GroupReport,
    LectureOut,
    NextLectureOut,
    PointsReport,
    RecordedReport,
    StudentReport,
)


def _lecture(x: StudentLecture) -> dict[str, object]:
    """The fields of a lecture that a guardian sees."""
    return {name: getattr(x, name) for name in LectureOut.model_fields}


async def _groups(session: AsyncSession, settings: Settings, user_id: UUID) -> list[GroupReport]:
    """The student's live courses with their lectures, by time."""
    lectures = await lectures_of(session, settings, user_id)
    # A student is in a handful of groups, so one small query each is fine.
    cohorts = [
        await get_cohort(session, cohort_id)
        for cohort_id in sorted(await list_user_cohorts(session, user_id))
    ]
    courses = await get_courses(session, {c.course_id for c in cohorts})
    result = []
    for cohort in cohorts:
        mine = [x for x in lectures if x.cohort_id == cohort.id]
        course = courses[cohort.course_id]
        result.append(
            GroupReport(
                id=cohort.id,
                course_title_en=course.title_en,
                course_title_ar=course.title_ar,
                name_en=cohort.name_en,
                name_ar=cohort.name_ar,
                timezone=cohort.timezone,
                attended=sum(x.state == "attended" for x in mine),
                held=sum(x.state in ("attended", "missed") for x in mine),
                lectures=[LectureOut(**_lecture(x)) for x in mine],  # type: ignore[arg-type]
            )
        )
    return result


def _next(groups: list[GroupReport]) -> NextLectureOut | None:
    """The soonest lecture that is running or still to come."""
    waiting = [(x, g) for g in groups for x in g.lectures if x.state in ("open", "coming")]
    if not waiting:
        return None
    lecture, group = min(waiting, key=lambda pair: pair[0].starts_at)
    return NextLectureOut(
        **lecture.model_dump(),
        course_title_en=group.course_title_en,
        course_title_ar=group.course_title_ar,
        timezone=group.timezone,
    )


async def _exercises(session: AsyncSession, user_id: UUID) -> list[ExerciseReport]:
    """Exercises the student can answer now, or already did."""
    return [
        ExerciseReport(
            id=view.exercise.id,
            title_en=view.exercise.title_en,
            title_ar=view.exercise.title_ar,
            course_title_en=view.course.title_en,
            course_title_ar=view.course.title_ar,
            questions=view.questions,
            best=view.progress.best.right_count if view.progress.best else None,
            tries_used=view.progress.used,
            max_tries=view.exercise.max_tries,
            finished=view.progress.finished,
        )
        for view in await list_for_student(session, user_id)
        if view.open or view.progress.used
    ]


async def points_of(
    session: AsyncSession, user_id: UUID, *, weeks_back: int = 0
) -> PointsReport | None:
    """The student's points; None while points are off or outside ages 9 to 17."""
    if not (await points.get_values(session)).enabled:
        return None
    try:
        await points.student_group(session, user_id)
    except NotFoundError:
        return None
    week, total = await points.totals_of(session, user_id, weeks_back=weeks_back)
    return PointsReport(this_week=week, total=total)


async def report_of(
    session: AsyncSession, settings: Settings, user_id: UUID, full_name: str
) -> StudentReport:
    """Everything about one student. The caller has checked who is asking."""
    groups = await _groups(session, settings, user_id)
    return StudentReport(
        id=user_id,
        full_name=full_name,
        next_lecture=_next(groups),
        groups=groups,
        courses=[
            RecordedReport(
                id=view.course.id,
                title_en=view.course.title_en,
                title_ar=view.course.title_ar,
                done=view.done,
                lessons=len(view.lessons),
                percent=view.percent,
            )
            for view in await my_courses(session, user_id)
        ],
        exercises=await _exercises(session, user_id),
        points=await points_of(session, user_id),
    )
