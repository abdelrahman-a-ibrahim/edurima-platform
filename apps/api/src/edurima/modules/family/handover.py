"""An account becomes its student's own at 18 (#412).

Until then a guardian (#373) or a school (#382) owns it. From the birthday on:

- the guardian can't change, stop, download or delete it any more
  (``service._young_child``), and a consent they took back no longer stops it;
- the student adds an email and confirms it from that mailbox, with a new
  password. ``auth`` then removes the guardian and the school from the account.

Until the student does that, the guardian or school can still set a new
password, so a forgotten one doesn't lock the student out.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import ForbiddenError
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import managed
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.family.models import YoungStudent
from edurima.modules.family.service import OLDEST, ages_of, today

log = get_logger(__name__)
# Students handled in one run; the rest come in the next.
BATCH = 100


async def is_available(session: AsyncSession, user_id: UUID) -> bool:
    """Whether the account is somebody else's and its student is an adult.

    Without a birth date we don't know, so the answer is no.
    """
    account = (await managed.get_accounts(session, {user_id})).get(user_id)
    age = (await ages_of(session, {user_id})).get(user_id)
    return account is not None and account.email is None and age is not None and age > OLDEST


async def request(session: AsyncSession, user_id: UUID, *, email: str, password: str) -> None:
    """Send the link to the student's own address.

    Raises:
        ForbiddenError: Under 18, or already their own account (``not_adult_student``).
        WrongPasswordError: Not the account's password.
    """
    if not await is_available(session, user_id):
        raise ForbiddenError("Not available for this account.", reason="not_adult_student")
    await managed.request_own_email(session, user_id, email=email, password=password)


async def handle_birthdays(session: AsyncSession, settings: Settings) -> int:
    """Once for each student who is 18 now: open a stopped account and tell the guardian.

    A school's account has no guardian: its student sees the note on the site.
    """
    # The same whole years as ``service.aged``, so 29 February fits.
    age = func.date_part("year", func.age(today(), YoungStudent.birth_date))
    due = list(
        await session.scalars(
            select(YoungStudent)
            .where(
                YoungStudent.tenant_id == current_tenant(),
                YoungStudent.grown_up_at.is_(None),
                age > OLDEST,
            )
            .order_by(YoungStudent.id)
            .limit(BATCH)
            .with_for_update(skip_locked=True)
        )
    )
    accounts = await managed.get_accounts(session, {row.user_id for row in due})
    owners = {a.guardian_id for a in accounts.values() if a.guardian_id is not None}
    guardians = await get_user_contacts(session, owners)
    for row in due:
        row.grown_up_at = datetime.now(UTC)
        account = accounts[row.user_id]
        if account.awaiting_consent:
            await managed.set_awaiting_consent(session, account, False)
        guardian = guardians.get(account.guardian_id) if account.guardian_id else None
        if guardian is None or not account.is_active:
            continue
        await enqueue_job(
            session,
            "notifications.send_grown_up",
            {
                "user_id": str(guardian.user_id),
                "email": guardian.email,
                "locale": guardian.locale,
                "name": guardian.full_name,
                "student": account.full_name,
                "username": account.username or "",
                "link": f"{settings.web_base_url}/{guardian.locale}/login",
            },
            tenant_id=current_tenant(),
            dedupe_key=f"grown-up:{account.id}",
        )
    await session.flush()
    log.info("birthdays_handled", count=len(due))
    return len(due)
