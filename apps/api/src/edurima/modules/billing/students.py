"""Who a group or recorded course is for, and asking a guardian to buy it (#374, #403).

The rules are in ``family.places``; here they are turned into what the checkout
page shows, and into the email a guardian gets when their child asks.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import BadRequestError, NotFoundError
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.managed import list_children
from edurima.modules.auth.service import UserContact, get_user_contact
from edurima.modules.billing import items
from edurima.modules.billing.schemas import CheckoutStudentOut, CheckoutStudentsOut
from edurima.modules.billing.service import AlreadyEnrolledError
from edurima.modules.family.places import NotEligibleError, student_for
from edurima.modules.family.service import today
from edurima.modules.learning.lessons import get_course_on_sale


async def line_for(
    session: AsyncSession, cohort_id: UUID | None, course_id: UUID | None
) -> items.Line:
    """The one thing the request is about; the caller checked that one id is set.

    Raises:
        NotFoundError: A recorded course that isn't on sale.
    """
    if course_id is not None:
        return items.Line("course", (await get_course_on_sale(session, course_id)).id)
    if cohort_id is None:
        raise NotFoundError()
    return items.Line("cohort", cohort_id)


async def _problem(
    session: AsyncSession, settings: Settings, caller_id: UUID, student_id: UUID, line: items.Line
) -> str | None:
    """Why this student can't get the place from this caller; None if they can."""
    if not await items.plan(session, line.item_type, line.item_id, student_id, set()):
        return "enrolled"
    [(course_id, starts_on)] = (await items.starts_on(session, [line])).items()
    try:
        await student_for(
            session,
            settings,
            caller_id=caller_id,
            student_id=student_id,
            course_id=course_id,
            starts_on=starts_on,
        )
    except NotEligibleError as error:
        return str(error.extra["reason"])
    return None


async def _contact(session: AsyncSession, user_id: UUID) -> UserContact:
    """The caller; a deleted account can't get here with a valid session."""
    contact = await get_user_contact(session, user_id)
    if contact is None:
        raise NotFoundError()
    return contact


async def options(
    session: AsyncSession, settings: Settings, user_id: UUID, line: items.Line
) -> CheckoutStudentsOut:
    """The caller and their children, each with the reason they can't take the place."""
    me = await _contact(session, user_id)
    young = await items.is_young(session, line)
    # Only a young course can be bought for somebody else.
    children = await list_children(session, user_id) if young else []
    return CheckoutStudentsOut(
        young=young,
        me=CheckoutStudentOut(
            id=user_id,
            full_name=me.full_name,
            problem=await _problem(session, settings, user_id, user_id, line),
        ),
        has_guardian=me.guardian_id is not None,
        children=[
            CheckoutStudentOut(
                id=child.id,
                full_name=child.full_name,
                problem=await _problem(session, settings, user_id, child.id, line),
            )
            for child in children
        ],
    )


async def ask_guardian(
    session: AsyncSession, settings: Settings, user_id: UUID, line: items.Line
) -> None:
    """Email the guardian a link to buy this for the child; once a day for each item.

    Raises:
        BadRequestError: The account has no guardian (``no_guardian``).
        AlreadyEnrolledError, NotEligibleError, NotFoundError.
    """
    child = await _contact(session, user_id)
    if child.guardian_id is None:
        raise BadRequestError("This account has no guardian.", reason="no_guardian")
    if not await items.plan(session, line.item_type, line.item_id, user_id, set()):
        raise AlreadyEnrolledError()
    [(course_id, starts_on)] = (await items.starts_on(session, [line])).items()
    await student_for(
        session,
        settings,
        caller_id=user_id,
        student_id=None,
        course_id=course_id,
        starts_on=starts_on,
        paying=False,
    )
    guardian = await _contact(session, child.guardian_id)
    item = await items.describe(session, line)
    if item is None:
        raise NotFoundError()
    ar = guardian.locale == "ar"
    # A recorded course has its own checkout page: its slug isn't a group's.
    page = f"course/{item.slug}" if line.item_type == "course" else item.slug
    await enqueue_job(
        session,
        "notifications.send_guardian_request",
        {
            "email": guardian.email,
            "name": guardian.full_name,
            "locale": guardian.locale,
            "user_id": str(user_id),
            "student": child.full_name,
            "item_type": line.item_type,
            "course_title": item.course_title_ar if ar else item.course_title_en,
            "cohort_name": item.name_ar if ar else item.name_en,
            "cohort_starts_on": item.starts_on.isoformat() if item.starts_on else "",
            "link": f"{settings.web_base_url}/{guardian.locale}/checkout/{page}?student={user_id}",
        },
        tenant_id=current_tenant(),
        dedupe_key=f"ask-guardian:{user_id}:{line.item_id}:{today()}",
    )
