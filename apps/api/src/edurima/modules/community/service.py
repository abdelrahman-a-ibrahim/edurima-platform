"""Community rules (#356): writing, answering, liking and taking down.

Callers pass a ``Member`` from ``access.py``. Every function that takes the id of
a post or comment first checks that the member may see its space.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import and_, delete, func, literal_column, or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from edurima.core.ids import new_id
from edurima.core.tenancy import current_tenant
from edurima.modules.community.access import Member, get_space, list_spaces
from edurima.modules.community.models import (
    SEARCH_VECTOR,
    CommunityComment,
    CommunityLike,
    CommunityPost,
    CommunitySpace,
)

# Like Skool: a feed with many pinned posts hides the new ones.
MAX_PINNED = 3
# A runaway thread stays readable, and one request never loads more than this.
MAX_COMMENTS = 1000
# Like Discourse: spam lives on links, and anyone can open an account. Members
# without any course may add this many links to one text.
MAX_NEW_MEMBER_LINKS = 2
LINK = re.compile(r"https?://|www\.", re.IGNORECASE)


class LockedError(ConflictError):
    """The post takes no more comments or edits."""

    code = "post_locked"
    title = "This post is locked"


@dataclass(frozen=True)
class FeedFilter:
    """What the member asked the feed for."""

    space_id: UUID | None = None
    # "unanswered": questions without an accepted answer. "mine": the member's own posts.
    view: str = "all"
    search: str = ""


@dataclass(frozen=True)
class FeedCursor:
    """Where the next page starts: the last post's activity time and id."""

    at: datetime
    id: UUID


def _now() -> datetime:
    return datetime.now(UTC)


# --- Reading ---------------------------------------------------------------------------------
def _visible_posts(member: Member) -> Any:
    """Posts that were not taken down, without the hidden ones of other people.

    Callers still limit the spaces.
    """
    stmt = select(CommunityPost).where(
        CommunityPost.tenant_id == current_tenant(), CommunityPost.removed_at.is_(None)
    )
    if member.is_admin:
        return stmt
    # Instructors see hidden posts in the spaces of the courses they teach.
    moderated = select(CommunitySpace.id).where(
        CommunitySpace.tenant_id == current_tenant(), CommunitySpace.course_id.in_(member.teaches)
    )
    return stmt.where(
        or_(
            CommunityPost.hidden_at.is_(None),
            CommunityPost.author_id == member.user_id,
            CommunityPost.space_id.in_(moderated),
        )
    )


async def feed(
    session: AsyncSession,
    member: Member,
    query: FeedFilter,
    *,
    limit: int,
    after: FeedCursor | None,
) -> list[CommunityPost]:
    """Posts the member may see, latest activity first (up to ``limit``).

    Raises:
        NotFoundError: The space is unknown or not for this member.
    """
    if query.space_id is not None:
        spaces = [(await get_space(session, member, query.space_id)).id]
    else:
        spaces = [space.id for space in await list_spaces(session, member) if not space.archived]
    stmt = _visible_posts(member).where(CommunityPost.space_id.in_(spaces))
    if query.view == "unanswered":
        stmt = stmt.where(CommunityPost.kind == "question", CommunityPost.answer_id.is_(None))
    elif query.view == "mine":
        stmt = stmt.where(CommunityPost.author_id == member.user_id)
    if query.search:
        # websearch_to_tsquery accepts anything people type and never fails.
        words = func.websearch_to_tsquery(literal_column("'simple'::regconfig"), query.search)
        stmt = stmt.where(literal_column(SEARCH_VECTOR).op("@@")(words))
    if after is not None:
        stmt = stmt.where(
            tuple_(CommunityPost.last_activity_at, CommunityPost.id) < tuple_(after.at, after.id)
        )
    rows = await session.scalars(
        stmt.order_by(CommunityPost.last_activity_at.desc(), CommunityPost.id.desc()).limit(limit)
    )
    return list(rows)


async def pinned(session: AsyncSession, member: Member, space_id: UUID) -> list[CommunityPost]:
    """The pinned posts of one space, latest activity first."""
    space = await get_space(session, member, space_id)
    rows = await session.scalars(
        _visible_posts(member)
        .where(CommunityPost.space_id == space.id, CommunityPost.pinned)
        .order_by(CommunityPost.last_activity_at.desc())
        .limit(MAX_PINNED)
    )
    return list(rows)


async def get_post(
    session: AsyncSession, member: Member, post_id: UUID, *, lock: bool = False
) -> tuple[CommunityPost, CommunitySpace]:
    """One post and its space.

    Raises:
        NotFoundError: Unknown, taken down, hidden, or in a space the member can't see.
    """
    stmt = _visible_posts(member).where(CommunityPost.id == post_id)
    post = await session.scalar(stmt.with_for_update() if lock else stmt)
    if post is None:
        raise NotFoundError("Post not found.")
    try:
        return post, await get_space(session, member, post.space_id)
    except NotFoundError as exc:
        # The same answer as for an unknown post, so ids can't be probed.
        raise NotFoundError("Post not found.") from exc


async def list_comments(session: AsyncSession, post_id: UUID) -> list[CommunityComment]:
    """The comments of a post the caller has already checked, oldest first.

    A removed comment is included only while it still has replies under it.
    """
    rows = list(
        await session.scalars(
            select(CommunityComment)
            .where(
                CommunityComment.tenant_id == current_tenant(), CommunityComment.post_id == post_id
            )
            .order_by(CommunityComment.id)
            .limit(MAX_COMMENTS)
        )
    )
    parents = {row.parent_id for row in rows if row.removed_at is None}
    return [row for row in rows if row.removed_at is None or row.id in parents]


def sees_comment(member: Member, comment: CommunityComment, space: CommunitySpace) -> bool:
    """Whether the member may read this comment: hidden ones only its author and staff."""
    return (
        comment.hidden_at is None
        or comment.author_id == member.user_id
        or member.is_staff_in(space)
    )


async def get_comment(
    session: AsyncSession, member: Member, comment_id: UUID
) -> tuple[CommunityComment, CommunityPost, CommunitySpace]:
    """A comment that is not removed, with its (locked) post and space."""
    comment = await session.scalar(
        select(CommunityComment).where(
            CommunityComment.tenant_id == current_tenant(),
            CommunityComment.id == comment_id,
            CommunityComment.removed_at.is_(None),
        )
    )
    if comment is None:
        raise NotFoundError("Comment not found.")
    post, space = await get_post(session, member, comment.post_id, lock=True)
    # Someone may have removed it while we waited for the lock.
    await session.refresh(comment)
    if comment.removed_at is not None or not sees_comment(member, comment, space):
        raise NotFoundError("Comment not found.")
    return comment, post, space


async def liked_ids(session: AsyncSession, user_id: UUID, ids: set[UUID]) -> set[UUID]:
    """Which of these posts and comments the member likes."""
    if not ids:
        return set()
    rows = await session.execute(
        select(CommunityLike.post_id, CommunityLike.comment_id).where(
            CommunityLike.tenant_id == current_tenant(),
            CommunityLike.user_id == user_id,
            or_(CommunityLike.post_id.in_(ids), CommunityLike.comment_id.in_(ids)),
        )
    )
    return {liked for row in rows for liked in row if liked is not None}


# --- Writing ---------------------------------------------------------------------------------
def _check_links(member: Member, *texts: str) -> None:
    """Few links for accounts that never joined a course.

    Raises:
        BadRequestError: Too many links.
    """
    if member.role != "student" or member.studies:
        return
    if sum(len(LINK.findall(text)) for text in texts) > MAX_NEW_MEMBER_LINKS:
        raise BadRequestError("Too many links.", reason="too_many_links")


async def create_post(
    session: AsyncSession, member: Member, *, space_id: UUID, kind: str, title: str, body: str
) -> CommunityPost:
    """Publish a post.

    Raises:
        NotFoundError: The space is not for this member.
        ForbiddenError: Only staff write posts in this space.
        ConflictError: The space is closed.
        BadRequestError: Too many links.
    """
    space = await get_space(session, member, space_id)
    if space.archived:
        raise ConflictError("This space is closed.", reason="space_closed")
    if space.staff_posts_only and not member.is_staff_in(space):
        raise ForbiddenError("Only the team writes posts here.", reason="staff_posts_only")
    _check_links(member, title, body)
    post = CommunityPost(
        id=new_id(),
        tenant_id=current_tenant(),
        space_id=space.id,
        author_id=member.user_id,
        kind=kind,
        title=title,
        body=body,
        last_activity_at=_now(),
    )
    session.add(post)
    await session.flush()
    return post


def _own(member: Member, author_id: UUID) -> None:
    """Only authors change their words; staff can take them down, never rewrite them."""
    if author_id != member.user_id:
        raise ForbiddenError("Only the author can edit this.", reason="not_author")


async def edit_post(
    session: AsyncSession, member: Member, post_id: UUID, *, title: str, body: str
) -> CommunityPost:
    """Change the author's own post.

    Raises:
        NotFoundError, ForbiddenError, LockedError, BadRequestError.
    """
    post, _ = await get_post(session, member, post_id, lock=True)
    _own(member, post.author_id)
    if post.locked:
        raise LockedError()
    _check_links(member, title, body)
    if (post.title, post.body) != (title, body):
        post.title, post.body, post.edited_at = title, body, _now()
    return post


async def add_comment(
    session: AsyncSession, member: Member, post_id: UUID, *, body: str, parent_id: UUID | None
) -> tuple[CommunityComment, dict[UUID, str]]:
    """Comment on a post, or reply to a comment.

    A reply to a reply joins the same top-level comment, so threads stay one level deep.

    Returns:
        The comment, and whom to tell about it (id -> kind of notice).

    Raises:
        NotFoundError: The post, or the comment replied to, is gone.
        LockedError: The post is locked.
        BadRequestError: Too many links.
    """
    post, _ = await get_post(session, member, post_id, lock=True)
    if post.locked:
        raise LockedError()
    if post.comment_count >= MAX_COMMENTS:
        raise ConflictError("This post is full. Start a new one.", reason="too_many_comments")
    people = {post.author_id: "comment"}
    if parent_id is not None:
        parent = await session.scalar(
            select(CommunityComment).where(
                CommunityComment.tenant_id == current_tenant(),
                CommunityComment.id == parent_id,
                CommunityComment.post_id == post.id,
                CommunityComment.removed_at.is_(None),
                CommunityComment.hidden_at.is_(None),
            )
        )
        if parent is None:
            raise NotFoundError("Comment not found.")
        # The person replied to, even when that was a reply itself.
        people[parent.author_id] = "reply"
        parent_id = parent.parent_id or parent.id
    _check_links(member, body)
    comment = CommunityComment(
        id=new_id(),
        tenant_id=current_tenant(),
        post_id=post.id,
        parent_id=parent_id,
        author_id=member.user_id,
        body=body,
    )
    session.add(comment)
    post.comment_count += 1
    post.last_activity_at = _now()
    await session.flush()
    return comment, people


async def edit_comment(
    session: AsyncSession, member: Member, comment_id: UUID, *, body: str
) -> CommunityComment:
    """Change the author's own comment.

    Raises:
        NotFoundError, ForbiddenError, LockedError, BadRequestError.
    """
    comment, post, _ = await get_comment(session, member, comment_id)
    _own(member, comment.author_id)
    if post.locked:
        raise LockedError()
    _check_links(member, body)
    if comment.body != body:
        comment.body, comment.edited_at = body, _now()
    return comment


# --- Taking down -----------------------------------------------------------------------------
async def remove_post(session: AsyncSession, member: Member, post_id: UUID) -> CommunityPost:
    """Take down a post with its comments: its author, or staff of the space.

    Raises:
        NotFoundError, ForbiddenError.
    """
    post, space = await get_post(session, member, post_id, lock=True)
    mine = post.author_id == member.user_id
    if not mine and not member.is_staff_in(space):
        raise ForbiddenError("You can't delete this post.", reason="not_author")
    post.removed_at, post.removed_by = _now(), "author" if mine else "staff"
    post.pinned = False
    return post


async def remove_comment(
    session: AsyncSession, member: Member, comment_id: UUID
) -> CommunityComment:
    """Take down one comment; replies under it stay.

    Raises:
        NotFoundError, ForbiddenError.
    """
    comment, post, space = await get_comment(session, member, comment_id)
    mine = comment.author_id == member.user_id
    if not mine and not member.is_staff_in(space):
        raise ForbiddenError("You can't delete this comment.", reason="not_author")
    comment.removed_at, comment.removed_by = _now(), "author" if mine else "staff"
    post.comment_count = max(post.comment_count - 1, 0)
    if post.answer_id == comment.id:
        post.answer_id = None
    return comment


# --- Answers, pins and locks -----------------------------------------------------------------
async def set_answer(
    session: AsyncSession, member: Member, post_id: UUID, comment_id: UUID | None
) -> CommunityComment | None:
    """Accept a comment as the answer (None takes it back): the asker, or staff.

    Returns the accepted comment.

    Raises:
        NotFoundError, ForbiddenError.
        BadRequestError: The post is not a question.
    """
    post, space = await get_post(session, member, post_id, lock=True)
    if post.author_id != member.user_id and not member.is_staff_in(space):
        raise ForbiddenError("Only the person who asked can do this.", reason="not_author")
    if post.kind != "question":
        raise BadRequestError("Only questions have an answer.", reason="not_a_question")
    found: CommunityComment | None = None
    if comment_id is not None:
        found = await session.scalar(
            select(CommunityComment).where(
                CommunityComment.tenant_id == current_tenant(),
                CommunityComment.id == comment_id,
                CommunityComment.post_id == post.id,
                CommunityComment.removed_at.is_(None),
            )
        )
        if found is None:
            raise NotFoundError("Comment not found.")
    post.answer_id = comment_id
    return found


async def set_flags(
    session: AsyncSession,
    member: Member,
    post_id: UUID,
    *,
    is_pinned: bool | None,
    is_locked: bool | None,
) -> CommunityPost:
    """Pin or lock a post; staff of the space only.

    Raises:
        NotFoundError, ForbiddenError.
        ConflictError: The space already has ``MAX_PINNED`` pinned posts.
    """
    post, space = await get_post(session, member, post_id, lock=True)
    if not member.is_staff_in(space):
        raise ForbiddenError()
    if is_pinned and not post.pinned:
        # One pin at a time per space, or two admins could pass the limit together.
        await session.execute(
            select(CommunitySpace.id).where(CommunitySpace.id == space.id).with_for_update()
        )
        count = await session.scalar(
            select(func.count())
            .select_from(CommunityPost)
            .where(
                CommunityPost.tenant_id == current_tenant(),
                CommunityPost.space_id == space.id,
                CommunityPost.pinned,
            )
        )
        if (count or 0) >= MAX_PINNED:
            raise ConflictError("Unpin another post first.", reason="too_many_pinned")
    if is_pinned is not None:
        post.pinned = is_pinned
    if is_locked is not None:
        post.locked = is_locked
    return post


# --- Likes -----------------------------------------------------------------------------------
async def set_like(
    session: AsyncSession,
    member: Member,
    *,
    post_id: UUID | None = None,
    comment_id: UUID | None = None,
    on: bool,
) -> int:
    """Like or unlike one post or comment; returns the new count. Safe to repeat.

    Raises:
        NotFoundError: Unknown, or in a space the member can't see.
    """
    target: type[CommunityPost] | type[CommunityComment]
    if comment_id is not None:
        await get_comment(session, member, comment_id)
        target, target_id = CommunityComment, comment_id
    elif post_id is not None:
        await get_post(session, member, post_id, lock=True)
        target, target_id = CommunityPost, post_id
    else:
        raise ValueError("Nothing to like")

    # The database decides whether anything changed, so two clicks count once.
    if on:
        result = await session.execute(
            insert(CommunityLike)
            .values(
                id=new_id(),
                tenant_id=current_tenant(),
                user_id=member.user_id,
                post_id=post_id,
                comment_id=comment_id,
            )
            .on_conflict_do_nothing()
        )
    else:
        same = (
            CommunityLike.comment_id == comment_id
            if comment_id is not None
            else CommunityLike.post_id == post_id
        )
        result = await session.execute(
            delete(CommunityLike).where(
                CommunityLike.tenant_id == current_tenant(),
                CommunityLike.user_id == member.user_id,
                same,
            )
        )
    changed: int = result.rowcount  # type: ignore[attr-defined]
    count = await session.scalar(
        update(target)
        .where(and_(target.tenant_id == current_tenant(), target.id == target_id))
        # A like is not an edit: keep updated_at.
        .values(
            like_count=target.like_count + (changed if on else -changed),
            updated_at=target.updated_at,
        )
        .returning(target.like_count)
        .execution_options(synchronize_session=False)
    )
    return count or 0
