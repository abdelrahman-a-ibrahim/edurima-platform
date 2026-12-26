"""Accounts as an admin sees them: find, suspend, sign out, change the role (#422).

Suspending is not deleting: ``is_active`` goes off and every session ends, the
data stays, and restoring brings all of it back. Admin accounts are out of
reach here, so one admin can't lock out another; an operator manages those.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.logging import get_logger
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import service
from edurima.modules.auth.models import User

log = get_logger(__name__)

PersonState = Literal["active", "suspended", "unconfirmed", "waiting_consent"]


class AdminAccountError(ConflictError):
    """Admins are managed by an operator, not from the panel."""

    code = "admin_account"
    title = "Admin accounts can't be changed here"


@dataclass(frozen=True)
class Person:
    """One account in the list."""

    id: UUID
    full_name: str
    # Its own address; empty for a child's or a school's account, which has a username.
    email: str | None
    username: str | None
    role: str
    state: PersonState
    created_at: datetime
    last_login_at: datetime | None
    # Who answers for a child's account.
    guardian_id: UUID | None
    guardian_name: str | None
    guardian_email: str | None


@dataclass(frozen=True)
class PersonDetail(Person):
    """One account on its own page."""

    phone: str | None
    locale: str
    school_account: bool
    two_step: bool
    google: bool
    # Devices signed in now.
    devices: int
    # A guardian's children: id and name.
    children: list[tuple[UUID, str]]


def _state(user: User) -> PersonState:
    """What the account can do, in one word."""
    if not user.is_active:
        return "suspended"
    if user.awaiting_consent:
        return "waiting_consent"
    if user.email is not None and user.email_verified_at is None:
        return "unconfirmed"
    return "active"


def _person(user: User, guardian: User | None) -> Person:
    """The list's view of an account."""
    return Person(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        username=user.username,
        role=user.role,
        state=_state(user),
        created_at=user.created_at,
        last_login_at=user.last_login_at,
        guardian_id=user.guardian_id,
        guardian_name=guardian.full_name if guardian else None,
        guardian_email=guardian.email if guardian else None,
    )


async def search(
    session: AsyncSession,
    *,
    text: str = "",
    role: str | None = None,
    before_id: UUID | None = None,
    limit: int = 50,
) -> list[Person]:
    """Accounts whose name, email or username contains ``text``, newest first.

    Deleted accounts never show: nothing in them names a person any more.
    """
    guardian = aliased(User)
    query = (
        select(User, guardian)
        .outerjoin(guardian, guardian.id == User.guardian_id)
        .where(User.tenant_id == current_tenant(), User.deleted_at.is_(None))
    )
    if text:
        # autoescape: "%" and "_" typed by the admin mean themselves.
        query = query.where(
            or_(
                User.full_name.icontains(text, autoescape=True),
                User.email.icontains(text, autoescape=True),
                User.username.icontains(text, autoescape=True),
            )
        )
    if role is not None:
        query = query.where(User.role == role)
    if before_id is not None:
        query = query.where(User.id < before_id)
    rows = await session.execute(query.order_by(User.id.desc()).limit(limit))
    return [_person(user, parent) for user, parent in rows]


async def get(session: AsyncSession, user_id: UUID) -> PersonDetail:
    """One account.

    Raises:
        NotFoundError: Unknown or deleted.
    """
    user = await session.scalar(
        select(User).where(
            User.tenant_id == current_tenant(), User.id == user_id, User.deleted_at.is_(None)
        )
    )
    if user is None:
        raise NotFoundError()
    guardian = await session.get(User, user.guardian_id) if user.guardian_id else None
    children = await session.execute(
        select(User.id, User.full_name)
        .where(User.tenant_id == current_tenant(), User.guardian_id == user.id)
        .order_by(User.id)
    )
    return PersonDetail(
        **vars(_person(user, guardian)),
        phone=user.phone,
        locale=user.locale,
        school_account=user.school_account,
        two_step=user.mfa_enabled,
        google=user.google_sub is not None,
        devices=len(await service.active_sessions(session, user.id)),
        children=[(row.id, row.full_name) for row in children],
    )


async def _lock(session: AsyncSession, user_id: UUID) -> User:
    """The account to change, locked.

    Raises:
        NotFoundError: Unknown or deleted.
        AdminAccountError: It is an admin's, the caller's own included.
    """
    user = await session.scalar(
        select(User)
        .where(User.tenant_id == current_tenant(), User.id == user_id, User.deleted_at.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None:
        raise NotFoundError()
    if user.role == "admin":
        raise AdminAccountError()
    return user


async def suspend(session: AsyncSession, user_id: UUID) -> bool:
    """Stop the account and end its sessions; False if it was suspended already."""
    user = await _lock(session, user_id)
    if not user.is_active:
        return False
    user.is_active = False
    await service.logout_everywhere(session, user.id)
    log.info("account_suspended", user_id=str(user.id))
    return True


async def restore(session: AsyncSession, user_id: UUID) -> bool:
    """Let a suspended account in again; False if it wasn't suspended."""
    user = await _lock(session, user_id)
    if user.is_active:
        return False
    user.is_active = True
    log.info("account_restored", user_id=str(user.id))
    return True


async def sign_out(session: AsyncSession, user_id: UUID) -> int:
    """End every session of the account; returns how many devices were signed in."""
    user = await _lock(session, user_id)
    devices = len(await service.active_sessions(session, user.id))
    await service.logout_everywhere(session, user.id)
    return devices


# Why an account can't become an instructor's, by the reason the API answers with.
WHY_NOT = {
    "not_own_account": "This account belongs to a student.",
    "unconfirmed_account": "The account isn't active yet.",
    "has_children": "A guardian can't be staff.",
    "already_staff": "The account is staff already.",
}


async def _why_not_teach(session: AsyncSession, user: User) -> str | None:
    """The key in ``WHY_NOT`` that keeps this account from teaching, if any."""
    if user.role != "student":
        return "already_staff"
    if user.email is None or user.guardian_id is not None:
        return "not_own_account"
    if not user.is_active or user.email_verified_at is None:
        return "unconfirmed_account"
    if await session.scalar(
        select(exists().where(User.tenant_id == current_tenant(), User.guardian_id == user.id))
    ):
        return "has_children"
    return None


async def why_not_teach(session: AsyncSession, user_id: UUID, *, lock: bool = False) -> str | None:
    """Why this account can't become an instructor's (#476); None if it can.

    With ``lock`` the account is held until the end of the transaction, so that
    two requests of one person follow each other.

    Raises:
        NotFoundError: Unknown or deleted.
    """
    query = select(User).where(
        User.tenant_id == current_tenant(), User.id == user_id, User.deleted_at.is_(None)
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    user = await session.scalar(query)
    if user is None:
        raise NotFoundError()
    return await _why_not_teach(session, user)


async def change_role(
    session: AsyncSession, user_id: UUID, role: Literal["student", "instructor"]
) -> bool:
    """Make the account an instructor's or a student's; False if it already is.

    Its sessions end, so the next sign-in follows the new role's rules: an
    instructor sets up the second step then.

    Raises:
        ConflictError: To become an instructor, the account needs its own confirmed
            address (``not_own_account``, ``unconfirmed_account``) and no children
            under it (``has_children``): staff use an account of their own (#373).
    """
    user = await _lock(session, user_id)
    if user.role == role:
        return False
    if role == "instructor" and (reason := await _why_not_teach(session, user)):
        raise ConflictError(WHY_NOT[reason], reason=reason)
    user.role = role
    await service.logout_everywhere(session, user.id)
    log.info("account_role_changed", user_id=str(user.id), role=role)
    return True
