"""Reports, the admin's queue and suspensions (#358).

Members report a post or comment. When ``HIDE_AFTER`` different members have
reported it, it is hidden until an admin keeps or removes it. What staff write
is never hidden this way, so a few accounts can't silence the academy.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import BadRequestError, ForbiddenError, NotFoundError
from edurima.core.ids import new_id
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contact
from edurima.modules.community import service
from edurima.modules.community.access import Member
from edurima.modules.community.models import (
    CommunityComment,
    CommunityPost,
    CommunityReport,
    CommunitySuspension,
)

HIDE_AFTER = 3
# Reports read for one view of the queue.
QUEUE_LIMIT = 500


class SuspendedError(ForbiddenError):
    """The member may read, but not write."""

    code = "community_suspended"
    title = "You can't write in the community right now"


@dataclass(frozen=True)
class Target:
    """A post, or a comment."""

    post_id: UUID | None = None
    comment_id: UUID | None = None

    def __post_init__(self) -> None:
        """Exactly one of the two."""
        if (self.post_id is None) == (self.comment_id is None):
            raise BadRequestError("Name either a post or a comment.")

    @property
    def id(self) -> UUID:
        """The id of whichever it is."""
        found = self.comment_id or self.post_id
        assert found is not None  # noqa: S101 (checked above)
        return found


@dataclass
class QueueItem:
    """Something reported, with every report that waits for a decision."""

    post: CommunityPost
    # Set when the report is about a comment of that post.
    comment: CommunityComment | None
    reports: list[CommunityReport] = field(default_factory=list)

    @property
    def content(self) -> CommunityPost | CommunityComment:
        """What was reported."""
        return self.comment or self.post


def _open_reports(target: Target) -> list[object]:
    """Conditions: reports of this target that no admin has decided yet."""
    return [
        CommunityReport.tenant_id == current_tenant(),
        CommunityReport.post_id == target.post_id
        if target.post_id is not None
        else CommunityReport.comment_id == target.comment_id,
        CommunityReport.decided_at.is_(None),
    ]


async def _content(
    session: AsyncSession, member: Member, target: Target
) -> CommunityPost | CommunityComment:
    """The target, if the member may see it, with its post locked.

    Raises:
        NotFoundError: Unknown, removed, or not visible to this member.
    """
    if target.comment_id is not None:
        comment, _, _ = await service.get_comment(session, member, target.comment_id)
        return comment
    if target.post_id is None:
        raise NotFoundError("Post not found.")
    post, _ = await service.get_post(session, member, target.post_id, lock=True)
    return post


# --- Reports ---------------------------------------------------------------------------------
async def report(
    session: AsyncSession, member: Member, target: Target, *, reason: str, note: str
) -> None:
    """Report a post or comment. Repeating a report changes nothing.

    Raises:
        NotFoundError: The member can't see it.
        BadRequestError: It is their own.
    """
    content = await _content(session, member, target)
    if content.author_id == member.user_id:
        raise BadRequestError("You can delete your own post instead.", reason="own_content")
    await session.execute(
        insert(CommunityReport)
        .values(
            id=new_id(),
            tenant_id=current_tenant(),
            reporter_id=member.user_id,
            post_id=target.post_id,
            comment_id=target.comment_id,
            reason=reason,
            note=note,
        )
        .on_conflict_do_nothing()
    )
    # One row per member, so this counts different people. The post is locked, so
    # two reports at once can't both miss the limit.
    count = await session.scalar(
        select(func.count()).select_from(CommunityReport).where(*_open_reports(target))  # type: ignore[arg-type]
    )
    if content.hidden_at is None and (count or 0) >= HIDE_AFTER:
        author = await get_user_contact(session, content.author_id)
        if author is None or author.role == "student":
            content.hidden_at = datetime.now(UTC)


async def queue(session: AsyncSession) -> list[QueueItem]:
    """What waits for an admin: hidden things first, then the most reported."""
    tenant = current_tenant()
    rows = await session.execute(
        select(CommunityReport, CommunityComment, CommunityPost)
        .outerjoin(CommunityComment, CommunityComment.id == CommunityReport.comment_id)
        .join(
            CommunityPost,
            CommunityPost.id == func.coalesce(CommunityReport.post_id, CommunityComment.post_id),
        )
        .where(
            CommunityReport.tenant_id == tenant,
            CommunityReport.decided_at.is_(None),
            # Taken down since: nothing left to decide.
            CommunityPost.removed_at.is_(None),
            CommunityComment.removed_at.is_(None),
        )
        .order_by(CommunityReport.id)
        .limit(QUEUE_LIMIT)
    )
    items: dict[UUID, QueueItem] = {}
    for row, comment, post in rows:
        item = items.setdefault(row.comment_id or post.id, QueueItem(post, comment))
        item.reports.append(row)
    return sorted(
        items.values(), key=lambda item: (item.content.hidden_at is None, -len(item.reports))
    )


async def decide(session: AsyncSession, admin: Member, target: Target, *, keep: bool) -> None:
    """Keep the reported thing (and show it again), or take it down.

    Raises:
        NotFoundError: Already gone.
    """
    content = await _content(session, admin, target)
    if keep:
        content.hidden_at = None
    elif target.comment_id is not None:
        await service.remove_comment(session, admin, target.comment_id)
    elif target.post_id is not None:
        await service.remove_post(session, admin, target.post_id)
    await session.execute(
        update(CommunityReport)
        .where(*_open_reports(target))  # type: ignore[arg-type]
        .values(decided_at=func.now())
        .execution_options(synchronize_session=False)
    )


# --- Suspensions -----------------------------------------------------------------------------
async def get_suspension(session: AsyncSession, user_id: UUID) -> CommunitySuspension | None:
    """The member's suspension, if it still runs."""
    row: CommunitySuspension | None = await session.scalar(
        select(CommunitySuspension).where(
            CommunitySuspension.tenant_id == current_tenant(),
            CommunitySuspension.user_id == user_id,
            or_(CommunitySuspension.until.is_(None), CommunitySuspension.until > func.now()),
        )
    )
    return row


async def check_may_write(session: AsyncSession, member: Member) -> None:
    """Raise ``SuspendedError`` for a suspended member."""
    row = await get_suspension(session, member.user_id)
    if row is not None:
        raise SuspendedError(until=row.until.isoformat() if row.until else None)


async def list_suspensions(session: AsyncSession) -> list[CommunitySuspension]:
    """Everyone suspended now, latest first."""
    rows = await session.scalars(
        select(CommunitySuspension)
        .where(
            CommunitySuspension.tenant_id == current_tenant(),
            or_(CommunitySuspension.until.is_(None), CommunitySuspension.until > func.now()),
        )
        .order_by(CommunitySuspension.updated_at.desc())
    )
    return list(rows)


async def suspend(
    session: AsyncSession, user_id: UUID, *, days: int | None, reason: str
) -> datetime | None:
    """Stop a member from writing for some days, or until lifted; returns the end.

    Suspending again replaces the previous end and reason.

    Raises:
        NotFoundError: No such account.
        BadRequestError: Admins can't be suspended.
    """
    person = await get_user_contact(session, user_id)
    if person is None:
        raise NotFoundError("Member not found.")
    if person.role == "admin":
        raise BadRequestError("Admins can't be suspended.", reason="is_admin")
    until = datetime.now(UTC) + timedelta(days=days) if days is not None else None
    values = {"until": until, "reason": reason}
    await session.execute(
        insert(CommunitySuspension)
        .values(id=new_id(), tenant_id=current_tenant(), user_id=user_id, **values)
        .on_conflict_do_update(
            index_elements=["tenant_id", "user_id"], set_={**values, "updated_at": func.now()}
        )
    )
    return until


async def lift_suspension(session: AsyncSession, user_id: UUID) -> bool:
    """Let the member write again; returns whether they were suspended."""
    result = await session.execute(
        delete(CommunitySuspension).where(
            CommunitySuspension.tenant_id == current_tenant(),
            CommunitySuspension.user_id == user_id,
        )
    )
    return bool(result.rowcount)  # type: ignore[attr-defined]
