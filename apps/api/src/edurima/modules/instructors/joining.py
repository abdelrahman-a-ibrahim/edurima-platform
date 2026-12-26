"""The two ways to become an instructor (#476).

An admin invites an address, or a person applies and an admin decides. Both end in
``auth.people.change_role``, so the same conditions hold and the next sign-in asks
for the second step.

Whoever changes a role locks the account first, then the application or invitation.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import drop_queued, enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import managed, people
from edurima.modules.auth.service import find_user_by_email
from edurima.modules.instructors.models import InstructorApplication, InstructorInvitation
from edurima.modules.instructors.schemas import (
    AdminApplicationOut,
    ApplicationIn,
    ApplicationOut,
    JoiningOut,
    OpenInvitationOut,
    TeachingInvitationOut,
)

log = get_logger(__name__)

INVITATION_DAYS = 14
# How long a decided application and an accepted invitation stay.
KEEP_DAYS = 180
# More than an admin reads on one page.
LIST_LIMIT = 200
INVITATION_EMAIL = "notifications.send_instructor_invitation"
WELCOME_EMAIL = "notifications.send_instructor_welcome"
REFUSED_EMAIL = "notifications.send_instructor_refused"


# --- Reading rows -----------------------------------------------------------------------
async def _application_of(session: AsyncSession, user_id: UUID) -> InstructorApplication | None:
    """The application of one account."""
    found: InstructorApplication | None = await session.scalar(
        select(InstructorApplication).where(
            InstructorApplication.tenant_id == current_tenant(),
            InstructorApplication.user_id == user_id,
        )
    )
    return found


async def _get_application(
    session: AsyncSession, application_id: UUID, *, lock: bool = False
) -> InstructorApplication:
    """One application, for an admin.

    Raises:
        NotFoundError: Unknown, or taken back.
    """
    query = select(InstructorApplication).where(
        InstructorApplication.tenant_id == current_tenant(),
        InstructorApplication.id == application_id,
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = await session.scalar(query)
    if row is None:
        raise NotFoundError("Application not found.")
    return row


async def _my_email(session: AsyncSession, user_id: UUID) -> str:
    """The caller's own, proven address; empty for an account without one."""
    account = (await managed.get_accounts(session, {user_id})).get(user_id)
    if account is None or account.email is None or account.email_verified_at is None:
        return ""
    return account.email


async def _invitation_to(
    session: AsyncSession, user_id: UUID, *, lock: bool = False
) -> InstructorInvitation | None:
    """The open invitation to the caller's address."""
    email = await _my_email(session, user_id)
    if not email:
        return None
    query = select(InstructorInvitation).where(
        InstructorInvitation.tenant_id == current_tenant(),
        InstructorInvitation.email == email,
        InstructorInvitation.accepted_at.is_(None),
        InstructorInvitation.expires_at > datetime.now(UTC),
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    found: InstructorInvitation | None = await session.scalar(query)
    return found


def _out(row: InstructorApplication) -> ApplicationOut:
    """The applicant's view."""
    return ApplicationOut(
        id=row.id,
        topic=row.topic,
        about=row.about,
        link=row.link,
        status=row.status,
        reason=row.reason or "",
        created_at=row.created_at,
        decided_at=row.decided_at,
    )


# --- The person ---------------------------------------------------------------------------
async def mine(session: AsyncSession, user_id: UUID) -> JoiningOut:
    """Where the caller stands: application, invitation, and what stops them."""
    row = await _application_of(session, user_id)
    invitation = await _invitation_to(session, user_id)
    return JoiningOut.model_validate(
        {
            "application": _out(row) if row else None,
            "invitation": OpenInvitationOut(id=invitation.id, expires_at=invitation.expires_at)
            if invitation
            else None,
            "blocked": await people.why_not_teach(session, user_id),
        }
    )


async def apply(session: AsyncSession, user_id: UUID, body: ApplicationIn) -> ApplicationOut:
    """Send an application. A refused one makes room for a new one.

    Raises:
        ConflictError: This account can't teach (``people.WHY_NOT``), or
            ``application_waiting``: one is being read already.
    """
    # The lock makes a double click follow the first one.
    if reason := await people.why_not_teach(session, user_id, lock=True):
        raise ConflictError(people.WHY_NOT[reason], reason=reason)
    old = await _application_of(session, user_id)
    if old is not None:
        if old.status == "waiting":
            raise ConflictError("One is waiting already.", reason="application_waiting")
        # A new row has a new id: an admin's old page can't decide about new words.
        await session.delete(old)
        await session.flush()
    row = InstructorApplication(
        tenant_id=current_tenant(),
        user_id=user_id,
        topic=body.topic,
        about=body.about,
        link=body.link,
        status="waiting",
    )
    session.add(row)
    await session.flush()
    log.info("instructor_application_sent", application_id=str(row.id))
    return _out(row)


async def withdraw(session: AsyncSession, user_id: UUID) -> None:
    """Take back an application nobody decided about yet."""
    await session.execute(
        delete(InstructorApplication).where(
            InstructorApplication.tenant_id == current_tenant(),
            InstructorApplication.user_id == user_id,
            InstructorApplication.status == "waiting",
        )
    )


async def accept(session: AsyncSession, settings: Settings, user_id: UUID) -> None:
    """Accept the invitation to the caller's address: their account teaches from now on.

    Raises:
        NotFoundError: There is none, it expired, or an admin took it back.
        ConflictError: This account can't teach (``people.WHY_NOT``).
    """
    if await _invitation_to(session, user_id) is None:
        raise NotFoundError("No invitation.")
    await _make_instructor(session, settings, user_id, applied=False)
    # Taken back or answered in another window meanwhile: nothing of this stays.
    invitation = await _invitation_to(session, user_id, lock=True)
    if invitation is None:
        raise NotFoundError("No invitation.")
    invitation.accepted_at, invitation.user_id = datetime.now(UTC), user_id
    # An application that waited has its answer.
    await session.execute(
        update(InstructorApplication)
        .where(
            InstructorApplication.tenant_id == current_tenant(),
            InstructorApplication.user_id == user_id,
            InstructorApplication.status == "waiting",
        )
        .values(status="approved", decided_at=func.now())
    )
    log.info("instructor_invitation_accepted", invitation_id=str(invitation.id))


async def decline(session: AsyncSession, user_id: UUID) -> None:
    """Say no: the invitation is gone."""
    invitation = await _invitation_to(session, user_id, lock=True)
    if invitation is not None:
        await session.delete(invitation)


async def _make_instructor(
    session: AsyncSession, settings: Settings, user_id: UUID, *, applied: bool
) -> bool:
    """Change the role and queue the welcome email; False if they teach already.

    Raises:
        ConflictError: This account can't teach.
    """
    if not await people.change_role(session, user_id, "instructor"):
        return False
    account = (await managed.get_accounts(session, {user_id}))[user_id]
    # Through the login page: an open browser holds a student's session for some minutes.
    home = f"/{account.locale}/teaching/profile"
    await enqueue_job(
        session,
        WELCOME_EMAIL,
        {
            "email": account.email,
            "locale": account.locale,
            "name": account.full_name,
            "applied": applied,
            "link": f"{settings.web_base_url}/{account.locale}/login?next={home}",
        },
        tenant_id=current_tenant(),
    )
    return True


# --- Admins: applications -----------------------------------------------------------------
async def _waiting(session: AsyncSession) -> set[UUID]:
    """Ids of applications to decide about.

    One of a suspended account, or of somebody who teaches already, isn't among them.
    """
    rows = (
        await session.execute(
            select(InstructorApplication.id, InstructorApplication.user_id).where(
                InstructorApplication.tenant_id == current_tenant(),
                InstructorApplication.status == "waiting",
            )
        )
    ).all()
    accounts = await managed.get_accounts(session, {user_id for _, user_id in rows})
    return {
        application_id
        for application_id, user_id in rows
        if (account := accounts.get(user_id)) is not None
        and account.is_active
        and account.role == "student"
    }


async def count_waiting(session: AsyncSession) -> int:
    """How many applications an admin still has to decide about."""
    return len(await _waiting(session))


async def list_applications(session: AsyncSession) -> list[AdminApplicationOut]:
    """Those that wait, the oldest first; then the decided ones, the newest first."""
    waiting = await _waiting(session)
    rows = list(
        await session.scalars(
            select(InstructorApplication)
            .where(
                InstructorApplication.tenant_id == current_tenant(),
                or_(
                    InstructorApplication.id.in_(waiting),
                    InstructorApplication.status != "waiting",
                ),
            )
            .order_by(
                InstructorApplication.decided_at.desc().nulls_first(), InstructorApplication.id
            )
            .limit(LIST_LIMIT)
        )
    )
    accounts = await managed.get_accounts(session, {row.user_id for row in rows})
    return [
        AdminApplicationOut(
            **_out(row).model_dump(),
            user_id=row.user_id,
            full_name=accounts[row.user_id].full_name,
            email=accounts[row.user_id].email or "",
        )
        for row in rows
        if row.user_id in accounts
    ]


async def approve(session: AsyncSession, settings: Settings, application_id: UUID) -> UUID | None:
    """Make the applicant an instructor and congratulate them.

    Returns:
        The account whose role changed, or None if it taught already.

    Raises:
        NotFoundError: Unknown, or taken back.
        ConflictError: ``application_decided``, or the account can't teach any more.
    """
    row = await _get_application(session, application_id)
    if row.status != "waiting":
        raise ConflictError("Decided already.", reason="application_decided")
    changed = await _make_instructor(session, settings, row.user_id, applied=True)
    row = await _get_application(session, application_id, lock=True)
    if row.status != "waiting":
        raise ConflictError("Decided already.", reason="application_decided")
    row.status, row.decided_at = "approved", datetime.now(UTC)
    # An invitation to the same person has nothing left to offer.
    if invitation := await _invitation_to(session, row.user_id, lock=True):
        await cancel_invitation(session, invitation.id)
    await session.flush()
    return row.user_id if changed else None


async def reject(
    session: AsyncSession, settings: Settings, application_id: UUID, reason: str
) -> None:
    """Refuse an application; the reason goes to the applicant.

    Raises:
        NotFoundError: Unknown, or taken back.
        ConflictError: ``application_decided``.
    """
    row = await _get_application(session, application_id, lock=True)
    if row.status != "waiting":
        raise ConflictError("Decided already.", reason="application_decided")
    row.status, row.reason, row.decided_at = "rejected", reason, datetime.now(UTC)
    account = (await managed.get_accounts(session, {row.user_id}))[row.user_id]
    await enqueue_job(
        session,
        REFUSED_EMAIL,
        {
            "email": account.email or "",
            "locale": account.locale,
            "name": account.full_name,
            "reason": reason,
            "link": f"{settings.web_base_url}/{account.locale}/teach-with-us",
        },
        tenant_id=current_tenant(),
    )
    await session.flush()


# --- Admins: invitations ------------------------------------------------------------------
def _invitation_out(row: InstructorInvitation) -> TeachingInvitationOut:
    """The admin's view."""
    return TeachingInvitationOut(
        id=row.id,
        email=row.email,
        locale=row.locale,
        expires_at=row.expires_at,
        accepted_at=row.accepted_at,
        user_id=row.user_id,
    )


async def list_invitations(session: AsyncSession) -> list[TeachingInvitationOut]:
    """Open invitations and accepted ones, the open ones first."""
    rows = await session.scalars(
        select(InstructorInvitation)
        .where(
            InstructorInvitation.tenant_id == current_tenant(),
            or_(
                InstructorInvitation.accepted_at.is_not(None),
                InstructorInvitation.expires_at > datetime.now(UTC),
            ),
        )
        .order_by(
            InstructorInvitation.accepted_at.desc().nulls_first(), InstructorInvitation.id.desc()
        )
        .limit(LIST_LIMIT)
    )
    return [_invitation_out(row) for row in rows]


async def invite(
    session: AsyncSession, settings: Settings, email: str, locale: str
) -> TeachingInvitationOut:
    """Invite an address, or send its invitation again with a new date.

    Raises:
        ConflictError: The address has an account that can't teach: ``already_staff``,
            ``has_children``, ``not_own_account``.
    """
    email = email.lower()
    account = await find_user_by_email(session, email)
    if account is not None:
        reason = await people.why_not_teach(session, account.user_id)
        # An address that isn't confirmed yet will be by the time they accept.
        if reason and not (reason == "unconfirmed_account" and account.is_active):
            raise ConflictError(people.WHY_NOT[reason], reason=reason)
    expires_at = datetime.now(UTC) + timedelta(days=INVITATION_DAYS)
    again = {"locale": locale, "expires_at": expires_at, "accepted_at": None, "user_id": None}
    row = await session.scalar(
        insert(InstructorInvitation)
        .values(tenant_id=current_tenant(), email=email, locale=locale, expires_at=expires_at)
        .on_conflict_do_update(index_elements=["tenant_id", "email"], set_=again)
        .returning(InstructorInvitation)
        .execution_options(populate_existing=True)
    )
    assert row is not None  # noqa: S101 - an upsert always returns its row
    # An email with the old date may still be in the queue.
    await drop_queued(session, INVITATION_EMAIL, {"invitation_id": str(row.id)})
    await enqueue_job(
        session,
        INVITATION_EMAIL,
        {
            "invitation_id": str(row.id),
            "email": email,
            "locale": locale,
            "expires_at": expires_at.isoformat(),
            "link": f"{settings.web_base_url}/{locale}/teach-with-us",
        },
        tenant_id=current_tenant(),
    )
    return _invitation_out(row)


async def cancel_invitation(session: AsyncSession, invitation_id: UUID) -> bool:
    """Take an invitation back; False if there is none that waits."""
    gone = await session.scalar(
        delete(InstructorInvitation)
        .where(
            InstructorInvitation.tenant_id == current_tenant(),
            InstructorInvitation.id == invitation_id,
            InstructorInvitation.accepted_at.is_(None),
        )
        .returning(InstructorInvitation.id)
    )
    await drop_queued(session, INVITATION_EMAIL, {"invitation_id": str(invitation_id)})
    return gone is not None


# --- Cleaning up ----------------------------------------------------------------------------
async def purge(session: AsyncSession) -> int:
    """Delete invitations nobody answered in time, and what was settled long ago."""
    now = datetime.now(UTC)
    old = now - timedelta(days=KEEP_DAYS)
    invitations = await session.scalars(
        delete(InstructorInvitation)
        .where(
            InstructorInvitation.tenant_id == current_tenant(),
            or_(
                InstructorInvitation.accepted_at < old,
                InstructorInvitation.accepted_at.is_(None)
                & (InstructorInvitation.expires_at <= now),
            ),
        )
        .returning(InstructorInvitation.id)
    )
    applications = await session.scalars(
        delete(InstructorApplication)
        .where(
            InstructorApplication.tenant_id == current_tenant(),
            InstructorApplication.decided_at < old,
        )
        .returning(InstructorApplication.id)
    )
    return len(invitations.all()) + len(applications.all())
