"""How the classes of an organisation are doing (#384).

Collected from the modules that own the numbers: lessons in ``learning``, tries
in ``exercises``, attendance in ``cohorts``. A fixed number of queries, however
many students there are. Only the courses of the class are shown, never what a
student learns on their own. The router has already checked who is asking.

The numbers stay readable after the agreement ends: the school still has to
write its reports.
"""

import csv
import io
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.spreadsheet import UTF8_BOM, safe_cell
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.managed import get_accounts
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts.attendance import lectures_of_many
from edurima.modules.exercises.service import published_in, results_by
from edurima.modules.learning.lessons import lesson_counts
from edurima.modules.learning.progress import completed_by
from edurima.modules.organisations.dates import CAIRO, state_of
from edurima.modules.organisations.models import (
    Agreement,
    AgreementCourse,
    ClassCourse,
    ClassMember,
    Organisation,
    OrganisationClass,
    OrganisationMember,
)
from edurima.modules.organisations.permissions import Access, taught_by
from edurima.modules.organisations.schemas import (
    ClassProgressOut,
    ClassSummaryOut,
    CourseNumbersOut,
    ExerciseProgressOut,
    ProgressCourseOut,
    ResultOut,
    StudentProgressOut,
)

WEEK = timedelta(days=7)

# The first line of the file.
CSV_HEADINGS = {
    "en": (
        "Class", "Student", "Course", "Lessons done", "Lessons", "Exercises done", "Exercises",
        "Score (%)", "Lectures attended", "Lectures held", "Last activity",
    ),
    "ar": (
        "الفصل", "الطالب", "الدورة", "الدروس المكتملة", "الدروس", "التمارين المحلولة", "التمارين",
        "النتيجة (٪)", "المحاضرات التي حضرها", "المحاضرات المنعقدة", "آخر نشاط",
    ),
}  # fmt: skip


def percent(part: int, whole: int) -> int | None:
    """A share out of 100; None when there is nothing to divide by."""
    return min(100, part * 100 // whole) if whole else None


def _summary(
    class_id: UUID, courses: list[ProgressCourseOut], students: list[StudentProgressOut]
) -> ClassSummaryOut:
    """The class in a few numbers."""
    numbers = [n for s in students for n in s.courses]
    since = datetime.now(UTC) - WEEK
    return ClassSummaryOut(
        class_id=class_id,
        students=len(students),
        active=sum(s.last_active is not None and s.last_active >= since for s in students),
        lessons=percent(
            sum(n.lessons_done for n in numbers), len(students) * sum(c.lessons for c in courses)
        ),
        exercises=percent(
            sum(n.exercises_done for n in numbers),
            len(students) * sum(c.exercises for c in courses),
        ),
        score=percent(sum(n.right for n in numbers), sum(n.asked for n in numbers)),
        attendance=percent(sum(n.attended for n in numbers), sum(n.held for n in numbers)),
    )


async def progress_of(
    session: AsyncSession, settings: Settings, class_ids: set[UUID]
) -> list[ClassProgressOut]:
    """Every number of these classes, in the order the classes were made."""
    tenant = current_tenant()
    classes = (
        await session.execute(
            select(OrganisationClass, Agreement, Organisation.name)
            .join(Agreement, Agreement.id == OrganisationClass.agreement_id)
            .join(Organisation, Organisation.id == OrganisationClass.organisation_id)
            .where(OrganisationClass.tenant_id == tenant, OrganisationClass.id.in_(class_ids))
            .order_by(OrganisationClass.id)
        )
    ).all()

    # Who learns what: the students and the courses of each class.
    members: dict[UUID, list[tuple[UUID, UUID, datetime]]] = defaultdict(list)
    for class_id, member_id, user_id, joined in await session.execute(
        select(
            ClassMember.class_id,
            OrganisationMember.id,
            OrganisationMember.user_id,
            ClassMember.created_at,
        )
        .join(OrganisationMember, OrganisationMember.id == ClassMember.member_id)
        .where(
            ClassMember.tenant_id == tenant,
            ClassMember.class_id.in_(class_ids),
            OrganisationMember.role == "student",
        )
    ):
        members[class_id].append((member_id, user_id, joined))
    studies: dict[UUID, dict[UUID, tuple[UUID | None, datetime]]] = defaultdict(dict)
    for class_id, course_id, cohort_id, linked in await session.execute(
        select(
            ClassCourse.class_id,
            AgreementCourse.course_id,
            ClassCourse.cohort_id,
            ClassCourse.updated_at,
        )
        .join(AgreementCourse, AgreementCourse.id == ClassCourse.agreement_course_id)
        .where(ClassCourse.tenant_id == tenant, ClassCourse.class_id.in_(class_ids))
        .order_by(AgreementCourse.id)
    ):
        studies[class_id][course_id] = (cohort_id, linked)

    user_ids = {user_id for rows in members.values() for _, user_id, _ in rows}
    course_ids = {course_id for rows in studies.values() for course_id in rows}
    accounts = await get_accounts(session, user_ids)
    courses = await get_courses(session, course_ids)
    lessons = await lesson_counts(session, course_ids)
    watched = await completed_by(session, user_ids, course_ids)
    exercises = await published_in(session, course_ids)
    results = await results_by(session, user_ids, {e.id for e in exercises})

    # Since when each student is in which of our groups: they joined, and it was linked.
    places: dict[UUID, dict[UUID, datetime]] = {user_id: {} for user_id in user_ids}
    for class_id, rows in members.items():
        for _, user_id, joined in rows:
            for cohort_id, linked in studies[class_id].values():
                if cohort_id is not None:
                    since = max(joined, linked)
                    old = places[user_id].get(cohort_id)
                    places[user_id][cohort_id] = min(old, since) if old else since
    lectures = await lectures_of_many(session, settings, places)

    def numbers(user_id: UUID, course_id: UUID, cohort_id: UUID | None) -> CourseNumbersOut:
        """One student in one course."""
        tries = [
            results[user_id, e.id]
            for e in exercises
            if e.course_id == course_id and (user_id, e.id) in results
        ]
        mine = [x.state for x in lectures[user_id] if x.cohort_id == cohort_id]
        return CourseNumbersOut(
            course_id=course_id,
            lessons_done=watched[user_id, course_id][0] if (user_id, course_id) in watched else 0,
            exercises_done=len(tries),
            right=sum(r.right for r in tries),
            asked=sum(r.total for r in tries),
            attended=mine.count("attended"),
            held=mine.count("attended") + mine.count("missed"),
        )

    found = []
    for c, agreement, organisation_name in classes:
        studied = studies[c.id]
        own_exercises = [e for e in exercises if e.course_id in studied]
        students = []
        for member_id, user_id, _ in members[c.id]:
            tried = [
                (e.id, results[user_id, e.id]) for e in own_exercises if (user_id, e.id) in results
            ]
            moments = [r.last_at for _, r in tried] + [
                watched[user_id, course_id][1]
                for course_id in studied
                if (user_id, course_id) in watched
            ]
            students.append(
                StudentProgressOut(
                    member_id=member_id,
                    full_name=accounts[user_id].full_name,
                    last_active=max(moments, default=None),
                    courses=[numbers(user_id, x, cohort) for x, (cohort, _) in studied.items()],
                    results=[
                        ResultOut(exercise_id=i, right=r.right, total=r.total, tries=r.tries)
                        for i, r in tried
                    ],
                )
            )
        students.sort(key=lambda s: (s.full_name.casefold(), str(s.member_id)))
        course_rows = [
            ProgressCourseOut(
                id=x,
                title_en=courses[x].title_en,
                title_ar=courses[x].title_ar,
                kind="live" if courses[x].kind == "live" else "recorded",
                lessons=lessons.get(x, 0),
                exercises=sum(e.course_id == x for e in own_exercises),
            )
            for x in studied
        ]
        exercise_rows = []
        for e in own_exercises:
            best = [r for s in students for r in s.results if r.exercise_id == e.id]
            exercise_rows.append(
                ExerciseProgressOut(
                    id=e.id,
                    course_id=e.course_id,
                    title_en=e.title_en,
                    title_ar=e.title_ar,
                    done_by=len(best),
                    score=percent(sum(r.right for r in best), sum(r.total for r in best)),
                )
            )
        found.append(
            ClassProgressOut(
                id=c.id,
                name=c.name,
                organisation_id=c.organisation_id,
                organisation_name=organisation_name,
                state=state_of(agreement),
                summary=_summary(c.id, course_rows, students),
                courses=course_rows,
                exercises=exercise_rows,
                students=students,
            )
        )
    return found


async def visible_classes(session: AsyncSession, access: Access) -> set[UUID]:
    """The classes the caller may read: all for a manager, their own for a teacher."""
    query = select(OrganisationClass.id).where(
        OrganisationClass.tenant_id == current_tenant(),
        OrganisationClass.organisation_id == access.organisation.id,
    )
    if not access.manager:
        query = query.where(OrganisationClass.id.in_(await taught_by(session, access.user_id)))
    return set(await session.scalars(query))


def to_csv(classes: list[ClassProgressOut], locale: str) -> bytes:
    """One line per student and course, for Excel (UTF-8 with a byte-order mark)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_HEADINGS[locale])
    for c in classes:
        courses = {x.id: x for x in c.courses}
        for s in c.students:
            last = s.last_active.astimezone(CAIRO).strftime("%Y-%m-%d") if s.last_active else ""
            for n in s.courses:
                course = courses[n.course_id]
                score = percent(n.right, n.asked)
                writer.writerow(
                    [
                        safe_cell(c.name),
                        safe_cell(s.full_name),
                        safe_cell(course.title_ar if locale == "ar" else course.title_en),
                        n.lessons_done,
                        course.lessons,
                        n.exercises_done,
                        course.exercises,
                        "" if score is None else score,
                        n.attended,
                        n.held,
                        last,
                    ]
                )
    return (UTF8_BOM + buffer.getvalue()).encode()
