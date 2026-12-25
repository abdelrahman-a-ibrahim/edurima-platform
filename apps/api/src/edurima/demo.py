"""A small set of demo data, to see the platform with something in it (#409).

One NextGen course with a group, an exercise and some tries; one school with one
class; one account for each kind of person. For a developer's own computer only:
it refuses to run anywhere else.

Usage:
    uv run python -m edurima.demo            # add it, and print the password
    uv run python -m edurima.demo --remove   # take away exactly what it added

Everything has an address that starts with ``demo``. Running it again changes
nothing.
"""

import argparse
import asyncio
import secrets
import sys
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import DEFAULT_TENANT_ID, get_settings
from edurima.core.db.session import create_database
from edurima.core.tenancy import current_tenant, reset_current_tenant, set_current_tenant
from edurima.models import import_all_models
from edurima.modules.auth.models import User
from edurima.modules.auth.passwords import hash_password
from edurima.modules.catalog.models import Course, CourseUnit, YoungProfile
from edurima.modules.cohorts.models import Cohort, CohortInstructor, CohortSession
from edurima.modules.exercises.models import Exercise, ExerciseAttempt, ExerciseQuestion
from edurima.modules.family.models import YoungStudent
from edurima.modules.learning.models import Enrollment
from edurima.modules.organisations.dates import today
from edurima.modules.organisations.models import (
    Agreement,
    AgreementCourse,
    ClassCourse,
    ClassMember,
    Organisation,
    OrganisationClass,
    OrganisationMember,
)

COURSE = "demo-first-steps"
SCHOOL = "Demo School"
GROUP = "demo-group"

# Who logs in, by email or username: (login, name, role).
PEOPLE = (
    ("demo-instructor@example.com", "Mona Adel", "instructor"),
    ("demo-manager@example.com", "Hany Samir", "student"),
    ("demo-teacher@example.com", "Sara Nabil", "student"),
    ("demo-guardian@example.com", "Omar Farid", "student"),
)
# Children: (username, name, the guardian's or the school's account).
CHILDREN = (
    ("demo.youssef", "Youssef Omar", "guardian"),
    ("demo.laila", "Laila Hassan", "school"),
    ("demo.karim", "Karim Tarek", "school"),
)


async def load(session: AsyncSession, password: str) -> bool:
    """Add the demo data; False when it is already there (nothing changes)."""
    tenant = {"tenant_id": current_tenant()}
    exists = select(Course.id).where(Course.tenant_id == current_tenant(), Course.slug == COURSE)
    if await session.scalar(exists):
        return False

    async def add(row: Any) -> Any:
        """Store one row, so the next ones can point at it."""
        session.add(row)
        await session.flush()
        return row

    # 1. Accounts, all with the same password.
    hashed, now = hash_password(password), datetime.now(UTC)
    ids: dict[str, UUID] = {}
    for login, name, role in PEOPLE:
        user = User(
            **tenant,
            email=login,
            full_name=name,
            role=role,
            password_hash=hashed,
            locale="ar",
            email_verified_at=now,
        )
        ids[login] = (await add(user)).id
    guardian = ids["demo-guardian@example.com"]
    for login, name, owner in CHILDREN:
        child = User(
            **tenant,
            username=login,
            full_name=name,
            password_hash=hashed,
            locale="ar",
            guardian_id=guardian if owner == "guardian" else None,
            school_account=owner == "school",
        )
        ids[login] = (await add(child)).id
        birth = today() - timedelta(days=365 * 11)
        await add(YoungStudent(**tenant, user_id=ids[login], birth_date=birth))

    # 2. A NextGen course that is sold, with two units.
    course = await add(
        Course(
            **tenant,
            slug=COURSE,
            kind="live",
            status="published",
            audience="young",
            title_en="Demo: first steps in programming",
            title_ar="تجربة: الخطوات الأولى في البرمجة",
            summary_en="A demo course for trying the platform.",
            summary_ar="دورة تجريبية لتجربة المنصّة.",
            price_egp_minor=90_000,
            price_usd_minor=3_000,
        )
    )
    await add(
        YoungProfile(**tenant, course_id=course.id, subject="programming", age_min=9, age_max=11)
    )
    units = (("Orders in a row", "أوامر متتالية"), ("Choices", "الاختيارات"))
    for position, (en, ar) in enumerate(units, start=1):
        await add(
            CourseUnit(**tenant, course_id=course.id, position=position, title_en=en, title_ar=ar)
        )

    # 3. An open group: one lecture was three days ago, the next is in four days.
    first = (now - timedelta(days=3)).replace(minute=0, second=0, microsecond=0)
    cohort = await add(
        Cohort(
            **tenant,
            course_id=course.id,
            slug=GROUP,
            name_en="Demo group",
            name_ar="مجموعة تجريبية",
            status="open",
            starts_on=first.date(),
            seat_limit=10,
            seats_taken=1,
        )
    )
    for position, (en, ar) in enumerate(units, start=1):
        starts_at = first + timedelta(weeks=position - 1)
        await add(
            CohortSession(
                **tenant,
                cohort_id=cohort.id,
                position=position,
                title_en=en,
                title_ar=ar,
                starts_at=starts_at,
                duration_minutes=60,
                status="scheduled" if starts_at > now else "ended",
                ended_at=None if starts_at > now else starts_at + timedelta(hours=1),
                room_name=f"edurima-{secrets.token_hex(16)}",
            )
        )
    await add(
        CohortInstructor(**tenant, cohort_id=cohort.id, user_id=ids["demo-instructor@example.com"])
    )
    await add(
        Enrollment(**tenant, user_id=ids["demo.youssef"], cohort_id=cohort.id, source="manual")
    )

    # 4. A school whose class studies the course in that group.
    school = await add(Organisation(**tenant, name=SCHOOL, org_type="school"))
    agreement = await add(
        Agreement(
            **tenant,
            organisation_id=school.id,
            title="Grade 6",
            seats=5,
            starts_on=today() - timedelta(days=7),
            ends_on=today() + timedelta(days=90),
            status="active",
        )
    )
    agreed = await add(AgreementCourse(**tenant, agreement_id=agreement.id, course_id=course.id))
    group = await add(
        OrganisationClass(**tenant, organisation_id=school.id, agreement_id=agreement.id, name="6A")
    )
    await add(
        ClassCourse(**tenant, class_id=group.id, agreement_course_id=agreed.id, cohort_id=cohort.id)
    )
    manager = ids["demo-manager@example.com"]
    members = (
        ("demo-manager@example.com", "manager"),
        ("demo-teacher@example.com", "teacher"),
        ("demo.laila", "student"),
        ("demo.karim", "student"),
    )
    for login, role in members:
        student = role == "student"
        member = await add(
            OrganisationMember(
                **tenant,
                organisation_id=school.id,
                user_id=ids[login],
                role=role,
                consent_by=manager if student else None,
                consent_version="demo" if student else None,
                consent_locale="ar" if student else None,
            )
        )
        if role != "manager":
            await add(ClassMember(**tenant, class_id=group.id, member_id=member.id))

    # 5. An exercise with two questions: solved at the second try, half solved, not tried.
    exercise = await add(
        Exercise(
            **tenant,
            course_id=course.id,
            after_lecture=1,
            title_en="Orders for the robot",
            title_ar="أوامر للروبوت",
            max_tries=3,
            published=True,
        )
    )
    questions = [
        await add(
            ExerciseQuestion(
                **tenant,
                exercise_id=exercise.id,
                position=position,
                kind="number",
                prompt_en=en,
                prompt_ar=ar,
                accepted=[answer],
            )
        )
        for position, (en, ar, answer) in enumerate(
            (
                (
                    "The robot walks 3 steps, then 4 more. How many?",
                    "مشى الروبوت 3 خطوات ثم 4. كم خطوة؟",
                    "7",
                ),
                ("It repeats 2 steps 5 times. How many?", "كرّر خطوتين 5 مرات. كم خطوة؟", "10"),
            ),
            start=1,
        )
    ]
    tries = (
        ("demo.youssef", 1, ("7", "7")),
        ("demo.youssef", 2, ("7", "10")),
        ("demo.laila", 1, ("7", "25")),
    )
    for login, number, answers in tries:
        given = {str(q.id): [a] for q, a in zip(questions, answers, strict=True)}
        results = {str(q.id): [a] == q.accepted for q, a in zip(questions, answers, strict=True)}
        right = sum(results.values())
        await add(
            ExerciseAttempt(
                **tenant,
                exercise_id=exercise.id,
                user_id=ids[login],
                number=number,
                answers=given,
                results=results,
                right_count=right,
                total=len(questions),
                closed=right == len(questions),
            )
        )
    return True


async def remove(session: AsyncSession) -> None:
    """Take away what ``load`` added, and what hangs on it (tries, sessions, places)."""
    here = current_tenant()
    course = select(Course.id).where(Course.tenant_id == here, Course.slug == COURSE)
    cohorts = select(Cohort.id).where(Cohort.tenant_id == here, Cohort.course_id.in_(course))
    logins = [login for login, _, _ in PEOPLE]
    names = [login for login, _, _ in CHILDREN]
    people = select(User.id).where(
        User.tenant_id == here, User.email.in_(logins) | User.username.in_(names)
    )
    # Only the school whose manager is ours, whatever else is called the same.
    member_of = select(OrganisationMember.organisation_id).where(
        OrganisationMember.user_id.in_(people)
    )
    schools = list(
        await session.scalars(
            select(Organisation.id).where(
                Organisation.tenant_id == here,
                Organisation.name == SCHOOL,
                Organisation.id.in_(member_of),
            )
        )
    )
    # From the leaves up; the rest goes with its parent.
    for table in (OrganisationClass, OrganisationMember, Agreement):
        await session.execute(delete(table).where(table.organisation_id.in_(schools)))
    await session.execute(delete(Organisation).where(Organisation.id.in_(schools)))
    await session.execute(
        delete(Enrollment).where(Enrollment.cohort_id.in_(cohorts) | Enrollment.user_id.in_(people))
    )
    exercises = select(Exercise.id).where(Exercise.course_id.in_(course))
    await session.execute(delete(ExerciseAttempt).where(ExerciseAttempt.exercise_id.in_(exercises)))
    await session.execute(delete(Exercise).where(Exercise.course_id.in_(course)))
    await session.execute(delete(Cohort).where(Cohort.course_id.in_(course)))
    await session.execute(delete(Course).where(Course.id.in_(course)))
    # Children first: they point at their guardian.
    await session.execute(delete(User).where(User.tenant_id == here, User.username.in_(names)))
    await session.execute(delete(User).where(User.tenant_id == here, User.email.in_(logins)))


async def main(*, take_away: bool) -> int:
    """Run against ``DATABASE_URL`` in one transaction; returns the exit code."""
    settings = get_settings()
    # Known logins must never exist on a server that others can reach.
    if settings.edurima_env not in ("local", "test"):
        print(
            f"Demo data is for a local computer, not for {settings.edurima_env}.", file=sys.stderr
        )
        return 1
    import_all_models()
    password = f"demo-{secrets.token_urlsafe(9)}"
    database = create_database(settings)
    token = set_current_tenant(DEFAULT_TENANT_ID)
    try:
        async with database.write_factory() as session, session.begin():
            if take_away:
                await remove(session)
                done = "Demo data removed."
            elif await load(session, password):
                logins = "\n".join(login for login, _, _ in (*PEOPLE, *CHILDREN))
                done = f"Demo data added. Everybody's password: {password}\n{logins}"
            else:
                done = "The demo data is already there. Remove it first for a new password."
        # Only after the transaction: nothing is announced that didn't happen.
        print(done)
    except IntegrityError as error:
        # For example an order made with a demo account: orders are kept.
        print(f"Nothing changed, other data uses it: {error.orig}", file=sys.stderr)
        return 1
    finally:
        reset_current_tenant(token)
        await database.dispose()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Small demo data for a local computer.")
    parser.add_argument("--remove", action="store_true", help="take the demo data away")
    sys.exit(asyncio.run(main(take_away=parser.parse_args().remove)))
