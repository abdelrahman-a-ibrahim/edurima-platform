"""Requests to hear when a product opens (#454). Internal to the cohorts module.

The website promises "we'll tell you when it opens" for live courses, workshops,
recorded courses and labs; this keeps that promise with one email per person and
product. Like the alerts of one course (``alerts.py``), a request belongs to an
account, so the address is confirmed and nobody can sign up somebody else.
"""

from datetime import UTC, datetime
from typing import Literal, get_args
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.errors import ForbiddenError
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import active_users, get_user_contact, get_user_contacts
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts.models import LaunchAlert
from edurima.modules.cohorts.service import list_listed_cohorts
from edurima.modules.family.service import is_young

Product = Literal["live", "workshop", "recorded", "labs"]
PRODUCTS: tuple[Product, ...] = get_args(Product)
# These open with their first group. The website launches the other two, and only
# an admin knows when, so an admin sends their emails.
OPEN_WITH_A_GROUP: tuple[Product, ...] = ("live", "workshop")
ByHand = Literal["recorded", "labs"]

# The page of each product, for the link in the email.
PATHS: dict[str, str] = {
    "live": "/courses",
    "workshop": "/courses/workshops",
    "recorded": "/courses/recorded",
    "labs": "/labs",
}

# People told in one round; the rest are told by the next one.
BATCH = 200
MAX_GROUPS = 500


async def can_ask(session: AsyncSession, user_id: UUID) -> bool:
    """Adults with an address of their own: no students aged 9 to 17, no school accounts."""
    contact = await get_user_contact(session, user_id)
    return bool(contact and contact.email) and not await is_young(session, user_id)


async def asked(session: AsyncSession, user_id: UUID) -> list[str]:
    """The products the user waits for."""
    return list(
        await session.scalars(
            select(LaunchAlert.product)
            .where(LaunchAlert.tenant_id == current_tenant(), LaunchAlert.user_id == user_id)
            .order_by(LaunchAlert.product)
        )
    )


async def turn_on(session: AsyncSession, product: Product, user_id: UUID) -> None:
    """Ask for one email when the product opens; asking twice changes nothing.

    Raises:
        ForbiddenError: A student aged 9 to 17, or an account without an address.
    """
    if not await can_ask(session, user_id):
        raise ForbiddenError("This account can't ask for this email.", reason="young_account")
    await session.execute(
        insert(LaunchAlert)
        .values(tenant_id=current_tenant(), product=product, user_id=user_id)
        .on_conflict_do_nothing()
    )


async def turn_off(session: AsyncSession, product: Product, user_id: UUID) -> None:
    """Forget the request."""
    await session.execute(
        delete(LaunchAlert).where(
            LaunchAlert.tenant_id == current_tenant(),
            LaunchAlert.product == product,
            LaunchAlert.user_id == user_id,
        )
    )


async def waiting(session: AsyncSession) -> dict[str, int]:
    """How many people wait for each product and haven't been told yet."""
    rows = await session.execute(
        select(LaunchAlert.product, func.count())
        .where(LaunchAlert.tenant_id == current_tenant(), LaunchAlert.due_at.is_(None))
        .group_by(LaunchAlert.product)
    )
    counts = {product: count for product, count in rows}
    return {product: counts.get(product, 0) for product in PRODUCTS}


async def announce(session: AsyncSession, products: set[str]) -> int:
    """Mark everyone who waits for ``products``: the next rounds email them."""
    marked = await session.scalars(
        update(LaunchAlert)
        .where(
            LaunchAlert.tenant_id == current_tenant(),
            LaunchAlert.product.in_(products),
            LaunchAlert.due_at.is_(None),
        )
        .values(due_at=datetime.now(UTC))
        .returning(LaunchAlert.id)
    )
    return len(marked.all())


async def _open_with_groups(session: AsyncSession) -> set[str]:
    """Kinds of course with a group that adults can book now."""
    groups = [
        g for g in await list_listed_cohorts(session, limit=MAX_GROUPS, after_id=None) if g.bookable
    ]
    courses = await get_courses(session, {g.course_id for g in groups})
    return {
        course.kind
        for course in courses.values()
        if course.status == "published" and course.audience == "adult"
    } & set(OPEN_WITH_A_GROUP)


async def send_due(session: AsyncSession) -> int:
    """Email people whose product opened, then forget their requests.

    Returns how many requests were settled.
    """
    # Look at the groups only while somebody waits for them.
    counts = await waiting(session)
    if any(counts[product] for product in OPEN_WITH_A_GROUP):
        await announce(session, await _open_with_groups(session))

    due = list(
        await session.scalars(
            select(LaunchAlert)
            .where(LaunchAlert.tenant_id == current_tenant(), LaunchAlert.due_at.is_not(None))
            .order_by(LaunchAlert.id)
            .limit(BATCH)
            .with_for_update(skip_locked=True)
        )
    )
    people = {alert.user_id for alert in due}
    contacts = await get_user_contacts(session, people)
    active = await active_users(session, people)
    base = get_settings().web_base_url
    for alert in due:
        contact = contacts.get(alert.user_id)
        # Suspended accounts hear nothing; their request is settled all the same.
        if contact is not None and alert.user_id in active:
            await enqueue_job(
                session,
                "notifications.send_product_open",
                {
                    "email": contact.email,
                    "name": contact.full_name,
                    "locale": contact.locale,
                    "product": alert.product,
                    "link": f"{base}/{contact.locale}{PATHS[alert.product]}",
                },
                tenant_id=current_tenant(),
                # One email per request.
                dedupe_key=f"product-open:{alert.id}",
            )
        await session.delete(alert)
    await session.flush()
    return len(due)
