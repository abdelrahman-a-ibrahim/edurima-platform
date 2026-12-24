"""Telling members about comments, replies and accepted answers (#359).

1. ``tell`` stores a notice for the list in the platform and queues a check.
2. ``email_notice`` (worker, some minutes later) sends an email only if the
   notice is still unread. One email per post until the member comes back, so a
   lively discussion does not fill an inbox.

Nobody is told about their own actions, or about something they can't open: the
right to see it is checked when the notice is stored, listed and emailed.
"""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import CursorResult, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.errors import ForbiddenError, NotFoundError
from edurima.core.ids import new_id
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contact, get_user_contacts
from edurima.modules.community import service
from edurima.modules.community.access import Member, get_member, list_spaces
from edurima.modules.community.models import (
    CommunityComment,
    CommunityNotice,
    CommunityPost,
    CommunityPreference,
)
from edurima.modules.community.names import display_name

EMAIL_JOB = "community.email_notice"
# Someone reading right now sees the notice in the platform and needs no email.
EMAIL_AFTER = timedelta(minutes=5)
KEEP_FOR = timedelta(days=90)
LIST_LIMIT = 50


# --- Storing ---------------------------------------------------------------------------------
async def _can_open(
    session: AsyncSession, user_id: UUID, role: str, post_id: UUID, comment_id: UUID
) -> bool:
    """Whether this person may read the comment now."""
    try:
        # A young student has no community, so nothing to be told about (#375).
        member = await get_member(session, user_id, role)
        post, space = await service.get_post(session, member, post_id)
    except (NotFoundError, ForbiddenError):
        return False
    comment = await session.get(CommunityComment, comment_id)
    return (
        comment is not None
        and comment.post_id == post.id
        and comment.removed_at is None
        and service.sees_comment(member, comment, space)
    )


async def tell(
    session: AsyncSession, actor: Member, comment: CommunityComment, people: dict[UUID, str]
) -> None:
    """Store a notice about ``comment`` for each person (id -> kind), except the actor."""
    contacts = await get_user_contacts(session, set(people) - {actor.user_id})
    for user_id, person in contacts.items():
        if not await _can_open(session, user_id, person.role, comment.post_id, comment.id):
            continue
        notice_id = await session.scalar(
            insert(CommunityNotice)
            .values(
                id=new_id(),
                tenant_id=current_tenant(),
                user_id=user_id,
                kind=people[user_id],
                post_id=comment.post_id,
                comment_id=comment.id,
                actor_id=actor.user_id,
            )
            .on_conflict_do_nothing()
            .returning(CommunityNotice.id)
        )
        # None: they were told before.
        if notice_id is not None:
            await enqueue_job(
                session,
                EMAIL_JOB,
                {"notice_id": str(notice_id)},
                tenant_id=current_tenant(),
                run_at=datetime.now(UTC) + EMAIL_AFTER,
            )


# --- In the platform -------------------------------------------------------------------------
def _own(member: Member) -> list[Any]:
    """Conditions: the member's notices."""
    return [
        CommunityNotice.tenant_id == current_tenant(),
        CommunityNotice.user_id == member.user_id,
    ]


async def list_notices(
    session: AsyncSession, member: Member
) -> list[tuple[CommunityNotice, CommunityPost]]:
    """The latest notices with their posts, without anything the member can't open now."""
    spaces = [space.id for space in await list_spaces(session, member) if not space.archived]
    rows = await session.execute(
        select(CommunityNotice, CommunityPost)
        .join(CommunityPost, CommunityPost.id == CommunityNotice.post_id)
        .join(CommunityComment, CommunityComment.id == CommunityNotice.comment_id)
        .where(
            *_own(member),
            CommunityPost.space_id.in_(spaces),
            CommunityPost.removed_at.is_(None),
            CommunityPost.hidden_at.is_(None),
            CommunityComment.removed_at.is_(None),
            CommunityComment.hidden_at.is_(None),
        )
        .order_by(CommunityNotice.id.desc())
        .limit(LIST_LIMIT)
    )
    return [(notice, post) for notice, post in rows]


async def mark_read(session: AsyncSession, member: Member, post_id: UUID | None) -> None:
    """Mark the member's notices as read: all, or those about one post."""
    stmt = update(CommunityNotice).where(*_own(member), CommunityNotice.read_at.is_(None))
    if post_id is not None:
        stmt = stmt.where(CommunityNotice.post_id == post_id)
    await session.execute(
        stmt.values(read_at=func.now()).execution_options(synchronize_session=False)
    )


async def wants_email(session: AsyncSession, user_id: UUID) -> bool:
    """Whether the member gets notices by email (yes, unless they switched it off)."""
    choice = await session.scalar(
        select(CommunityPreference.email_notices).where(
            CommunityPreference.tenant_id == current_tenant(),
            CommunityPreference.user_id == user_id,
        )
    )
    return choice is not False


async def set_wants_email(session: AsyncSession, user_id: UUID, on: bool) -> None:
    """Switch emails on or off."""
    await session.execute(
        insert(CommunityPreference)
        .values(id=new_id(), tenant_id=current_tenant(), user_id=user_id, email_notices=on)
        .on_conflict_do_update(
            index_elements=["tenant_id", "user_id"],
            set_={"email_notices": on, "updated_at": func.now()},
        )
    )


# --- By email --------------------------------------------------------------------------------
async def email_notice(session: AsyncSession, settings: Settings, notice_id: UUID) -> bool:
    """Queue the email about one notice if it is still worth sending; returns whether it was."""
    notice = await session.scalar(
        select(CommunityNotice).where(
            CommunityNotice.tenant_id == current_tenant(), CommunityNotice.id == notice_id
        )
    )
    if notice is None or notice.read_at is not None or notice.emailed_at is not None:
        return False
    if not await wants_email(session, notice.user_id):
        return False
    # They already have an email about this post and have not been back.
    waiting = await session.scalar(
        select(CommunityNotice.id)
        .where(
            CommunityNotice.tenant_id == current_tenant(),
            CommunityNotice.user_id == notice.user_id,
            CommunityNotice.post_id == notice.post_id,
            CommunityNotice.emailed_at.is_not(None),
            CommunityNotice.read_at.is_(None),
        )
        .limit(1)
    )
    if waiting is not None:
        return False
    person = await get_user_contact(session, notice.user_id)
    # Things change in five minutes: a refund, a removed comment, a deleted account.
    if person is None or not await _can_open(
        session, person.user_id, person.role, notice.post_id, notice.comment_id
    ):
        return False
    post = await session.get(CommunityPost, notice.post_id)
    if post is None:
        return False
    base = f"{settings.web_base_url}/{person.locale}/community"
    await enqueue_job(
        session,
        "notifications.send_community_activity",
        {
            "email": person.email,
            "locale": person.locale,
            "name": person.full_name,
            "kind": notice.kind,
            "actor": display_name(await get_user_contact(session, notice.actor_id)),
            "post_title": post.title,
            "link": f"{base}/{post.id}#comment-{notice.comment_id}",
            "settings_link": f"{base}/notifications",
        },
        tenant_id=current_tenant(),
        dedupe_key=f"community-notice:{notice.id}",
    )
    notice.emailed_at = datetime.now(UTC)
    return True


async def purge_old(session: AsyncSession) -> int:
    """Delete notices older than ``KEEP_FOR``; returns how many."""
    gone: CursorResult[Any] = await session.execute(  # type: ignore[assignment]
        delete(CommunityNotice).where(
            CommunityNotice.tenant_id == current_tenant(),
            CommunityNotice.created_at < datetime.now(UTC) - KEEP_FOR,
        )
    )
    return gone.rowcount
