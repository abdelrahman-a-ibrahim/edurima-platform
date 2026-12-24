"""Who a place in a course may be for (#374).

The one answer to "may this account take this course for this student?", used
by checkout and by the waitlist. A course for ages 9 to 17 belongs to a student
of a fitting age: chosen by their guardian, or, from the consent age on, by
the student alone. Adults' courses are for the account's own owner.
"""

from datetime import date
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import ConflictError
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import managed
from edurima.modules.catalog.young import YoungCourse, get_young
from edurima.modules.family.models import YoungStudent
from edurima.modules.family.service import OLDEST, age_on, birth_dates, today


class NotEligibleError(ConflictError):
    """This account can't take this course for this student; ``reason`` says why.

    ``choose_student``: an adult has to say which child it is for.
    ``birth_date_needed``: we don't know the caller's age yet.
    ``guardian_buys``: under the consent age the guardian pays.
    ``age``: the course is for other ages. ``stopped``: no agreement in force.
    ``adult_course``: not a course for young students.
    """

    code = "not_eligible"
    title = "This course can't be taken for this student"


def _fits(course: YoungCourse, birth_date: date, starts_on: date | None) -> bool:
    """Whether the student's age fits, today or on the group's first day."""
    days = [today(), *([starts_on] if starts_on else [])]
    return any(course.age_min <= age_on(birth_date, day) <= course.age_max for day in days)


async def student_for(
    session: AsyncSession,
    settings: Settings,
    *,
    caller_id: UUID,
    student_id: UUID | None,
    course_id: UUID,
    starts_on: date | None = None,
    paying: bool = True,
) -> UUID:
    """The account that gets the place: ``student_id`` or the caller.

    ``paying`` is False for what a student under the consent age may do alone,
    such as joining a waitlist or asking their guardian.

    Raises:
        NotFoundError: ``student_id`` isn't one of the caller's children.
        NotEligibleError: See its reasons.
    """
    course = await get_young(session, course_id)
    if student_id is not None and student_id != caller_id:
        child = await managed.get_child(session, caller_id, student_id, lock=False)
        if course is None:
            raise NotEligibleError(reason="adult_course")
        if not _fits(course, (await birth_dates(session, {child.id}))[child.id], starts_on):
            raise NotEligibleError(reason="age")
        if child.awaiting_consent:
            raise NotEligibleError(reason="stopped")
        return child.id

    caller = (await managed.get_accounts(session, {caller_id})).get(caller_id)
    # Without an email of their own, it is a child's or a school's account.
    if course is None:
        if caller is not None and caller.email is None:
            raise NotEligibleError(reason="adult_course")
        return caller_id
    # A school's account (#382) only opens what the school agreed on: there is
    # nobody to send a receipt or a free seat to.
    if caller is not None and caller.school_account:
        raise NotEligibleError(reason="guardian_buys")
    born = (await birth_dates(session, {caller_id})).get(caller_id)
    if born is None:
        raise NotEligibleError(reason="birth_date_needed")
    age = age_on(born, today())
    if age > OLDEST:
        raise NotEligibleError(reason="choose_student")
    if not _fits(course, born, starts_on):
        raise NotEligibleError(reason="age")
    if paying and age < settings.guardian_consent_age:
        raise NotEligibleError(reason="guardian_buys")
    return caller_id


async def set_own_birth_date(
    session: AsyncSession, settings: Settings, user_id: UUID, birth_date: date
) -> None:
    """Remember the age of a student who opened their own account, at their first young course.

    It is asked once: nobody can try dates until a course accepts them.

    Raises:
        NotEligibleError: Under the consent age (a guardian creates the account), or an adult.
        ConflictError: We already have a date for this account (``birth_date_known``).
    """
    await managed.check_guardian(session, user_id)  # an own account, not a child's or staff's
    if (await birth_dates(session, {user_id})).get(user_id) is not None:
        raise ConflictError("We already have a date of birth.", reason="birth_date_known")
    age = age_on(birth_date, today())
    if age < settings.guardian_consent_age:
        raise NotEligibleError(reason="guardian_buys")
    if age > OLDEST:
        raise NotEligibleError(reason="choose_student")
    session.add(YoungStudent(tenant_id=current_tenant(), user_id=user_id, birth_date=birth_date))
    await session.flush()
