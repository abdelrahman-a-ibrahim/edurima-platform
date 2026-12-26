"""The two ways to become an instructor (#476, #482).

An admin invites an address, or a visitor applies without an account and an admin
approves. Both send a personal link; the person behind it opens the instructor's
account. Nothing here shows to students: teaching starts outside the login.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.logging import get_logger
from edurima.core.queue.jobs import drop_queued, enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import people
from edurima.modules.auth.tokens import hash_token, new_opaque_token
from edurima.modules.instructors.models import InstructorApplication, InstructorInvitation
from edurima.modules.instructors.schemas import (
    AcceptInvitationIn,
    AdminApplicationOut,
    ApplicationIn,
    OpenInvitationOut,
    TeachingInvitationOut,
)

log = get_logger(__name__)

INVITATION_DAYS = 14
# An admin still sees an expired invitation for a while, to send it again.
EXPIRED_DAYS = 30
# How long a decided application and an accepted invitation stay.
KEEP_DAYS = 180
# More than an admin reads on one page.
LIST_LIMIT = 200
INVITATION_EMAIL = "notifications.send_instructor_invitation"
APPROVED_EMAIL = "notifications.send_instructor_approved"
REFUSED_EMAIL = "notifications.send_instructor_refused"


# --- Visitors: applying ---------------------------------------------------------------------
async def apply(session: AsyncSession, body: ApplicationIn) -> None:
    """Keep an application for the admins.

    A filled trap field means a bot: nothing is stored, and the bot gets the same
    answer as everybody. Neither does the answer say whether the address has an account.
    """
    if body.website:
        log.info("instructor_application_trap")
        return
    row = InstructorApplication(
        tenant_id=current_tenant(), status="waiting", **body.model_dump(exclude={"website"})
    )
    session.add(row)
    await session.flush()
    log.info("instructor_application_sent", application_id=str(row.id))


# --- The person behind a link -----------------------------------------------------------------
async def _by_token(
    session: AsyncSession, token: str, *, lock: bool = False
) -> InstructorInvitation:
    """The open invitation a link belongs to.

    Raises:
        NotFoundError: Used, taken back, replaced by a newer email, or expired.
    """
    query = select(InstructorInvitation).where(
        InstructorInvitation.tenant_id == current_tenant(),
        InstructorInvitation.token_hash == hash_token(token),
        InstructorInvitation.accepted_at.is_(None),
        InstructorInvitation.expires_at > datetime.now(UTC),
    )
    row: InstructorInvitation | None = await session.scalar(
        query.with_for_update() if lock else query
    )
    if row is None:
        raise NotFoundError("This link doesn't work any more.")
    return row


async def open_invitation(session: AsyncSession, token: str) -> OpenInvitationOut:
    """What the page behind the link shows."""
    row = await _by_token(session, token)
    return OpenInvitationOut(
        email=row.email,
        full_name=row.full_name or "",
        has_account=await people.has_account(session, row.email),
        expires_at=row.expires_at,
    )


async def accept(
    session: AsyncSession, settings: Settings, body: AcceptInvitationIn, ip: str | None
) -> None:
    """Open the instructor's account; the link is used up.

    Raises:
        NotFoundError: The link doesn't work any more.
        BadRequestError, WeakPasswordError, ConflictError: See ``people.open_instructor``.
    """
    # The lock makes a double click wait, and then find the link used.
    row = await _by_token(session, body.token, lock=True)
    user_id = await people.open_instructor(
        session,
        settings,
        email=row.email,
        locale=row.locale,
        full_name=body.full_name,
        password=body.password,
        terms=body.terms,
        ip=ip,
    )
    row.accepted_at, row.user_id, row.token_hash = datetime.now(UTC), user_id, None
    await session.flush()
    log.info("instructor_invitation_accepted", invitation_id=str(row.id))


# --- Admins: applications -----------------------------------------------------------------
async def _waiting(session: AsyncSession, application_id: UUID) -> InstructorApplication:
    """One application to decide about, locked.

    Raises:
        NotFoundError: Unknown.
        ConflictError: ``application_decided``: somebody was faster.
    """
    row: InstructorApplication | None = await session.scalar(
        select(InstructorApplication)
        .where(
            InstructorApplication.tenant_id == current_tenant(),
            InstructorApplication.id == application_id,
        )
        .with_for_update()
    )
    if row is None:
        raise NotFoundError("Application not found.")
    if row.status != "waiting":
        raise ConflictError("Decided already.", reason="application_decided")
    return row


async def count_waiting(session: AsyncSession) -> int:
    """How many applications an admin still has to decide about."""
    return (
        await session.scalar(
            select(func.count())
            .select_from(InstructorApplication)
            .where(
                InstructorApplication.tenant_id == current_tenant(),
                InstructorApplication.status == "waiting",
            )
        )
        or 0
    )


async def list_applications(session: AsyncSession) -> list[AdminApplicationOut]:
    """Those that wait, the oldest first; then the decided ones, the newest first."""
    rows = await session.scalars(
        select(InstructorApplication)
        .where(InstructorApplication.tenant_id == current_tenant())
        .order_by(InstructorApplication.decided_at.desc().nulls_first(), InstructorApplication.id)
        .limit(LIST_LIMIT)
    )
    return [
        AdminApplicationOut(
            id=row.id,
            full_name=row.full_name,
            email=row.email,
            locale=row.locale,
            topic=row.topic,
            about=row.about,
            link=row.link,
            status=row.status,
            reason=row.reason or "",
            created_at=row.created_at,
            decided_at=row.decided_at,
        )
        for row in rows
    ]


async def approve(session: AsyncSession, settings: Settings, application_id: UUID) -> None:
    """Congratulate the applicant and send the link that opens their account.

    Raises:
        NotFoundError: Unknown.
        ConflictError: ``application_decided``, or the address has an account that
            can't teach (``people.WHY_NOT``).
    """
    row = await _waiting(session, application_id)
    row.status, row.decided_at = "approved", datetime.now(UTC)
    await _send_link(
        session, settings, APPROVED_EMAIL, row.email, row.locale, full_name=row.full_name
    )


async def reject(session: AsyncSession, application_id: UUID, reason: str) -> None:
    """Refuse an application; the reason goes to the applicant.

    Raises:
        NotFoundError: Unknown.
        ConflictError: ``application_decided``.
    """
    row = await _waiting(session, application_id)
    row.status, row.reason, row.decided_at = "rejected", reason, datetime.now(UTC)
    await enqueue_job(
        session,
        REFUSED_EMAIL,
        {"email": row.email, "locale": row.locale, "name": row.full_name, "reason": reason},
        tenant_id=current_tenant(),
    )
    await session.flush()


# --- Admins: invitations ------------------------------------------------------------------
async def _send_link(
    session: AsyncSession,
    settings: Settings,
    email_job: str,
    email: str,
    locale: str,
    *,
    full_name: str | None = None,
) -> InstructorInvitation:
    """Make or renew the invitation of an address, and queue the email with its link.

    Raises:
        ConflictError: The address has an account that can't teach (``people.WHY_NOT``).
    """
    if reason := await people.why_not_invite(session, email):
        raise ConflictError(people.WHY_NOT[reason], reason=reason)
    token = new_opaque_token()
    again = {
        "locale": locale,
        "token_hash": hash_token(token),
        "expires_at": datetime.now(UTC) + timedelta(days=INVITATION_DAYS),
        "accepted_at": None,
        "user_id": None,
    }
    # Sending an invitation again doesn't forget the name of the application.
    named = {"full_name": full_name} if full_name else {}
    row: InstructorInvitation | None = await session.scalar(
        insert(InstructorInvitation)
        .values(tenant_id=current_tenant(), email=email.lower(), **again, **named)
        .on_conflict_do_update(index_elements=["tenant_id", "email"], set_={**again, **named})
        .returning(InstructorInvitation)
        .execution_options(populate_existing=True)
    )
    assert row is not None  # noqa: S101 - an upsert always returns its row
    await _forget_emails(session, row.id)
    await enqueue_job(
        session,
        email_job,
        {
            "invitation_id": str(row.id),
            "email": row.email,
            "locale": locale,
            "name": row.full_name or "",
            "expires_at": row.expires_at.isoformat(),
            "link": f"{settings.web_base_url}/{locale}/instructor-invitation?token={token}",
        },
        tenant_id=current_tenant(),
    )
    return row


async def _forget_emails(session: AsyncSession, invitation_id: UUID) -> None:
    """Don't send an email whose link stopped working while it was in the queue."""
    for kind in (INVITATION_EMAIL, APPROVED_EMAIL):
        await drop_queued(session, kind, {"invitation_id": str(invitation_id)})


def _invitation_out(row: InstructorInvitation) -> TeachingInvitationOut:
    """The admin's view."""
    return TeachingInvitationOut(
        id=row.id,
        email=row.email,
        locale=row.locale,
        expires_at=row.expires_at,
        expired=row.accepted_at is None and row.expires_at <= datetime.now(UTC),
        accepted_at=row.accepted_at,
        user_id=row.user_id,
    )


async def list_invitations(session: AsyncSession) -> list[TeachingInvitationOut]:
    """Invitations without an answer, the newest first, then accepted ones."""
    rows = await session.scalars(
        select(InstructorInvitation)
        .where(InstructorInvitation.tenant_id == current_tenant())
        .order_by(
            InstructorInvitation.accepted_at.desc().nulls_first(), InstructorInvitation.id.desc()
        )
        .limit(LIST_LIMIT)
    )
    return [_invitation_out(row) for row in rows]


async def invite(
    session: AsyncSession, settings: Settings, email: str, locale: str
) -> TeachingInvitationOut:
    """Invite an address, or send its invitation again with a new link and date.

    Raises:
        ConflictError: The address has an account that can't teach (``people.WHY_NOT``).
    """
    return _invitation_out(await _send_link(session, settings, INVITATION_EMAIL, email, locale))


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
    await _forget_emails(session, invitation_id)
    return gone is not None


# --- Cleaning up ----------------------------------------------------------------------------
async def purge(session: AsyncSession) -> int:
    """Delete invitations nobody answered, and what was settled long ago."""
    now = datetime.now(UTC)
    old = now - timedelta(days=KEEP_DAYS)
    invitations = await session.scalars(
        delete(InstructorInvitation)
        .where(
            InstructorInvitation.tenant_id == current_tenant(),
            or_(
                InstructorInvitation.accepted_at < old,
                InstructorInvitation.accepted_at.is_(None)
                & (InstructorInvitation.expires_at < now - timedelta(days=EXPIRED_DAYS)),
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
