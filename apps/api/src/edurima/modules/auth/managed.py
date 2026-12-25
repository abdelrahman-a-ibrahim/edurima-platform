"""Accounts that somebody else owns: a guardian (#373) or a school (#382).

Only the ``family`` and ``organisations`` modules call this: they know ages,
consent and who belongs to a school. Here are the parts that touch an account:
its username, password, sessions and deletion.
"""

import asyncio
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from edurima.core.config import Settings
from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.logging import get_logger
from edurima.core.privacy import export_user_data
from edurima.core.tenancy import current_tenant
from edurima.modules.auth import service
from edurima.modules.auth.models import PRIVILEGED_ROLES, User
from edurima.modules.auth.passwords import hash_password, verify_password

log = get_logger(__name__)
# The name other modules use for the account they were given.
Account = User


async def check_guardian(session: AsyncSession, user_id: UUID) -> User:
    """The caller's account, if it may own children's accounts.

    Raises:
        ManagedAccountError: The caller is a child themselves.
        StaffAccountError: Staff use a separate, personal account.
    """
    user = await session.scalar(
        select(User).where(User.tenant_id == current_tenant(), User.id == user_id)
    )
    if user is None or not user.is_active:
        raise NotFoundError()
    if user.email is None:
        raise service.ManagedAccountError()
    if user.role in PRIVILEGED_ROLES:
        raise service.StaffAccountError()
    return user


async def get_child(
    session: AsyncSession, guardian_id: UUID, child_id: UUID, *, lock: bool = True
) -> User:
    """One of the guardian's own children, locked for a change unless only read.

    Raises:
        NotFoundError: Unknown, or somebody else's child.
    """
    query = select(User).where(
        User.tenant_id == current_tenant(),
        User.id == child_id,
        User.guardian_id == guardian_id,
    )
    # A read replica refuses row locks, so reading asks for none.
    child = await session.scalar(query.with_for_update() if lock else query)
    if child is None:
        raise NotFoundError()
    return child


async def list_children(session: AsyncSession, guardian_id: UUID) -> list[User]:
    """The guardian's children, in the order they were added."""
    rows = await session.scalars(
        select(User)
        .where(User.tenant_id == current_tenant(), User.guardian_id == guardian_id)
        .order_by(User.id)
    )
    return list(rows)


async def taken_usernames(session: AsyncSession, usernames: set[str]) -> set[str]:
    """Which of these usernames somebody already has."""
    rows = await session.scalars(
        select(User.username).where(
            User.tenant_id == current_tenant(), User.username.in_(usernames)
        )
    )
    return {name.lower() for name in rows if name}


async def _flush_username(session: AsyncSession) -> None:
    """Save new accounts.

    Raises:
        ConflictError: Two people chose the same name at the same moment.
    """
    try:
        await session.flush()
    except IntegrityError as error:
        raise ConflictError("This username is taken.", reason="username_taken") from error


async def create_child(
    session: AsyncSession,
    settings: Settings,
    guardian: User,
    *,
    username: str,
    password: str,
    full_name: str,
    awaiting_consent: bool,
) -> User:
    """Create a child's account; messages about it go to the guardian.

    Raises:
        ConflictError: The username is taken (``username_taken``).
        WeakPasswordError: The password is too easy to guess.
    """
    if await taken_usernames(session, {username}):
        raise ConflictError("This username is taken.", reason="username_taken")
    await service.validate_password(settings, password, username)
    child = User(
        tenant_id=current_tenant(),
        username=username,
        guardian_id=guardian.id,
        password_hash=hash_password(password),
        full_name=full_name,
        locale=guardian.locale,
        role="student",
        awaiting_consent=awaiting_consent,
    )
    session.add(child)
    await _flush_username(session)
    log.info("child_account_created", user_id=str(child.id), guardian_id=str(guardian.id))
    return child


async def create_school_students(
    session: AsyncSession, students: list[tuple[str, str, str]], *, locale: str
) -> list[User]:
    """Accounts a school makes for its students: (full name, username, password).

    The passwords are random (``new_password``), so they aren't looked up in breaches.

    Raises:
        ConflictError: A username was taken a moment ago (``username_taken``).
    """
    users = [
        User(
            tenant_id=current_tenant(),
            username=username,
            school_account=True,
            # Slow on purpose: in a thread, so a whole class doesn't hold up other requests.
            password_hash=await asyncio.to_thread(hash_password, password),
            full_name=full_name,
            locale=locale,
            role="student",
        )
        for full_name, username, password in students
    ]
    session.add_all(users)
    await _flush_username(session)
    log.info("school_accounts_created", count=len(users))
    return users


async def set_school_password(session: AsyncSession, student: User, password: str) -> None:
    """Give a school's account a new random password and sign it out everywhere."""
    student.password_hash = await asyncio.to_thread(hash_password, password)
    await service.logout_everywhere(session, student.id)


async def set_password(
    session: AsyncSession, settings: Settings, child: User, password: str
) -> None:
    """Give a child a new password and sign them out everywhere."""
    await service.validate_password(settings, password, child.username or "")
    child.password_hash = hash_password(password)
    await service.logout_everywhere(session, child.id)


async def set_awaiting_consent(session: AsyncSession, child: User, waiting: bool) -> None:
    """Stop or allow the child's login; stopping ends every session."""
    child.awaiting_consent = waiting
    if waiting:
        await service.logout_everywhere(session, child.id)
    await session.flush()


async def request_own_email(
    session: AsyncSession, user_id: UUID, *, email: str, password: str
) -> None:
    """Start giving the account to its student (see ``service.request_own_email``)."""
    await service.request_own_email(session, user_id=user_id, email=email, password=password)


async def erase_child(session: AsyncSession, child: User) -> None:
    """Erase a child's data and account."""
    await service.erase_account(session, child)


async def export_child(session: AsyncSession, child: User) -> dict[str, object]:
    """Everything we hold about a child, for the guardian."""
    return await export_user_data(session, child.id)


def password_matches(user: User, password: str) -> bool:
    """Whether ``password`` is the user's own (before something that can't be undone)."""
    return user.password_hash is not None and verify_password(user.password_hash, password)


def active_ids() -> Select[UUID]:
    """Ids of the accounts that may log in, as a query to join."""
    return select(User.id).where(
        User.tenant_id == current_tenant(),
        User.is_active.is_(True),
        User.awaiting_consent.is_(False),
    )


def guardian_ids() -> Select[UUID]:
    """Ids of guardians we can write to who have a child that may log in, as a query to join."""
    guardian = aliased(User)
    return (
        select(guardian.id.label("guardian_id"))
        .join(User, User.guardian_id == guardian.id)
        .where(
            User.tenant_id == current_tenant(),
            User.is_active.is_(True),
            User.awaiting_consent.is_(False),
            guardian.is_active.is_(True),
            guardian.email_verified_at.is_not(None),
        )
        .distinct()
    )


async def get_accounts(session: AsyncSession, ids: set[UUID]) -> dict[UUID, User]:
    """Accounts by id, for the admin list of young students."""
    rows = await session.scalars(
        select(User).where(User.tenant_id == current_tenant(), User.id.in_(ids))
    )
    return {user.id: user for user in rows}
