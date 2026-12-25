"""Community endpoints (#356): members read and write, staff moderate, admins manage spaces."""

import base64
import binascii
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import BadRequestError
from edurima.core.storage import Storage
from edurima.modules.admin.service import changed, snapshot
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import (
    AppSettings,
    CurrentUser,
    Principal,
    enforce_rate_limit,
    require_role,
)
from edurima.modules.auth.service import UserContact, get_user_contacts
from edurima.modules.community import access, images, moderation, notices, service, spaces
from edurima.modules.community.models import (
    CommunityComment,
    CommunityImage,
    CommunityPost,
    CommunitySpace,
)
from edurima.modules.community.names import display_name
from edurima.modules.community.schemas import (
    AdminSpaceIn,
    AdminSpaceOut,
    AdminSpacePatch,
    AnswerIn,
    AuthorOut,
    CommentEditIn,
    CommentIn,
    CommentOut,
    CreatedOut,
    DecisionIn,
    FeedOut,
    FlagsIn,
    ImageIn,
    ImageOut,
    ImageUploadIn,
    ImageUploadOut,
    LikesOut,
    MeIn,
    MeOut,
    NoticeOut,
    NoticesReadIn,
    PostEditIn,
    PostIn,
    PostOut,
    PostSummaryOut,
    ReportedOut,
    ReportIn,
    ReportOut,
    SpaceOut,
    SuspendIn,
    SuspensionOut,
    TargetIn,
)
from edurima.modules.media import service as media

router = APIRouter(tags=["community"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]

EXCERPT = 240
SPACE_FIELDS = (
    "slug",
    "title_en",
    "title_ar",
    "description_en",
    "description_ar",
    "course_id",
    "staff_posts_only",
    "position",
    "archived",
)


# --- The caller ------------------------------------------------------------------------------
async def _reader(user: CurrentUser, session: ReadSession) -> access.Member:
    """The caller, for requests that only read."""
    return await access.get_member(session, user.user_id, user.role)


async def _remover(user: CurrentUser, session: WriteSession) -> access.Member:
    """The caller, for taking things back; suspended members may do that too."""
    return await access.get_member(session, user.user_id, user.role)


async def _writer(
    member: Annotated[access.Member, Depends(_remover)], session: WriteSession
) -> access.Member:
    """The caller, for requests that add or change something: not when suspended."""
    await moderation.check_may_write(session, member)
    return member


Reader = Annotated[access.Member, Depends(_reader)]
Remover = Annotated[access.Member, Depends(_remover)]
Writer = Annotated[access.Member, Depends(_writer)]


async def _limit(request: Request, member: access.Member, action: str, per_hour: int) -> None:
    """Slow down floods; admins are not limited."""
    if not member.is_admin:
        await enforce_rate_limit(
            request, f"community:{action}:{member.user_id}", limit=per_hour, window_seconds=3600
        )


# --- Building answers ------------------------------------------------------------------------
def _author(person: UserContact | None) -> AuthorOut:
    """The public name, and whether they are staff."""
    name = display_name(person)
    return AuthorOut(
        name=name, staff=bool(name) and person is not None and person.role != "student"
    )


def _excerpt(body: str) -> str:
    """The start of the text on one line."""
    line = " ".join(body[: EXCERPT * 2].split())
    return line if len(line) <= EXCERPT else line[:EXCERPT].rstrip() + "…"


@dataclass(frozen=True)
class _Files:
    """Signs links to images."""

    storage: Storage
    settings: AppSettings

    def show(self, rows: Iterable[CommunityImage], *, mine: bool) -> list[ImageOut]:
        """Images that are ready; the author also sees what happened to the others."""
        return [
            ImageOut.model_validate(
                {
                    "id": image.id,
                    "status": image.status,
                    "url": media.image_url(self.storage, self.settings, images.clean_key(image))
                    if image.status == "ready"
                    else None,
                    "alt": image.alt,
                    "width": image.width,
                    "height": image.height,
                }
            )
            for image in rows
            if mine or image.status == "ready"
        ]


Files = Annotated[_Files, Depends()]


def _summary(
    post: CommunityPost,
    people: dict[UUID, UserContact],
    liked: set[UUID],
    pictures: list[ImageOut],
) -> PostSummaryOut:
    """A post as the feed shows it."""
    return PostSummaryOut(
        id=post.id,
        space_id=post.space_id,
        kind="question" if post.kind == "question" else "discussion",
        title=post.title,
        excerpt=_excerpt(post.body),
        author=_author(people.get(post.author_id)),
        images=pictures,
        answered=post.answer_id is not None,
        pinned=post.pinned,
        locked=post.locked,
        hidden=post.hidden_at is not None,
        comment_count=post.comment_count,
        like_count=post.like_count,
        liked=post.id in liked,
        created_at=post.created_at,
        last_activity_at=post.last_activity_at,
    )


async def _summaries(
    session: AsyncSession, member: access.Member, files: _Files, posts: Iterable[CommunityPost]
) -> list[PostSummaryOut]:
    """Feed rows with names, likes and images: three queries for the whole page."""
    rows = list(posts)
    people = await get_user_contacts(session, {post.author_id for post in rows})
    liked = await service.liked_ids(session, member.user_id, {post.id for post in rows})
    pictures = await images.of_posts(session, {post.id for post in rows})
    return [
        _summary(
            post,
            people,
            liked,
            files.show(pictures.get(post.id, []), mine=post.author_id == member.user_id),
        )
        for post in rows
    ]


def _comment_out(
    comment: CommunityComment,
    post: CommunityPost,
    member: access.Member,
    space: CommunitySpace,
    *,
    people: dict[UUID, UserContact],
    liked: set[UUID],
) -> CommentOut:
    """A comment; a removed one, or one hidden from the caller, keeps only its place."""
    removed = comment.removed_at is not None
    staff = member.is_staff_in(space)
    # Nothing but the place.
    closed = removed or not service.sees_comment(member, comment, space)
    mine = comment.author_id == member.user_id
    return CommentOut(
        id=comment.id,
        parent_id=comment.parent_id,
        author=None if closed else _author(people.get(comment.author_id)),
        body="" if closed else comment.body,
        removed=removed,
        hidden=comment.hidden_at is not None and not removed,
        is_answer=comment.id == post.answer_id,
        like_count=0 if closed else comment.like_count,
        liked=comment.id in liked,
        created_at=comment.created_at,
        edited_at=None if closed else comment.edited_at,
        mine=mine,
        can_edit=mine and not removed and not post.locked,
        can_delete=(mine or staff) and not removed,
    )


async def _post_out(
    session: AsyncSession,
    member: access.Member,
    files: _Files,
    post: CommunityPost,
    space: CommunitySpace,
) -> PostOut:
    """A post with its comments and what the caller may do."""
    comments = await service.list_comments(session, post.id)
    people = await get_user_contacts(
        session, {post.author_id, *(c.author_id for c in comments if c.removed_at is None)}
    )
    liked = await service.liked_ids(session, member.user_id, {post.id, *(c.id for c in comments)})
    staff = member.is_staff_in(space)
    mine = post.author_id == member.user_id
    pictures = (await images.of_posts(session, {post.id})).get(post.id, [])
    return PostOut(
        **_summary(post, people, liked, files.show(pictures, mine=mine)).model_dump(),
        body=post.body,
        edited_at=post.edited_at,
        mine=mine,
        can_edit=mine and not post.locked,
        can_delete=mine or staff,
        can_accept=(mine or staff) and post.kind == "question",
        can_moderate=staff,
        comments=[
            _comment_out(c, post, member, space, people=people, liked=liked) for c in comments
        ],
    )


def _encode(post: CommunityPost) -> str:
    """The cursor after this post."""
    raw = f"{post.last_activity_at.isoformat()}|{post.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode(cursor: str) -> service.FeedCursor:
    """Read a cursor made by ``_encode``."""
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        at, _, post_id = raw.partition("|")
        moment = datetime.fromisoformat(at)
        if moment.tzinfo is None:
            raise ValueError("no time zone")
        return service.FeedCursor(moment, UUID(post_id))
    except (binascii.Error, ValueError) as exc:
        raise BadRequestError("Invalid pagination cursor.") from exc


# --- Reading ---------------------------------------------------------------------------------
@router.get("/community/me")
async def get_me(member: Reader, session: ReadSession) -> MeOut:
    """The caller's own state: suspension, unread notices and settings."""
    row = await moderation.get_suspension(session, member.user_id)
    found = await notices.list_notices(session, member)
    return MeOut(
        suspended=row is not None,
        suspended_until=row.until if row else None,
        unread=sum(notice.read_at is None for notice, _ in found),
        email_notices=await notices.wants_email(session, member.user_id),
    )


@router.put("/community/me", status_code=status.HTTP_204_NO_CONTENT)
async def update_me(body: MeIn, user: CurrentUser, session: WriteSession) -> None:
    """Switch emails about the community on or off."""
    await notices.set_wants_email(session, user.user_id, body.email_notices)


@router.get("/community/notices")
async def list_notices(member: Reader, session: ReadSession) -> list[NoticeOut]:
    """The latest comments, replies and accepted answers for the caller."""
    rows = await notices.list_notices(session, member)
    people = await get_user_contacts(session, {notice.actor_id for notice, _ in rows})
    return [
        NoticeOut.model_validate(
            {
                "id": notice.id,
                "kind": notice.kind,
                "post_id": post.id,
                "post_title": post.title,
                "comment_id": notice.comment_id,
                "actor": _author(people.get(notice.actor_id)),
                "read": notice.read_at is not None,
                "created_at": notice.created_at,
            }
        )
        for notice, post in rows
    ]


@router.post("/community/notices/read", status_code=status.HTTP_204_NO_CONTENT)
async def read_notices(body: NoticesReadIn, member: Remover, session: WriteSession) -> None:
    """Mark notices as read: all, or those about one post."""
    await notices.mark_read(session, member, body.post_id)


@router.get("/community/spaces")
async def list_spaces(member: Reader, session: ReadSession) -> list[SpaceOut]:
    """The spaces the caller sees: the general ones, and those of their courses."""
    return [
        SpaceOut(
            id=space.id,
            slug=space.slug,
            title_en=space.title_en,
            title_ar=space.title_ar,
            description_en=space.description_en,
            description_ar=space.description_ar,
            course_id=space.course_id,
            can_post=not space.staff_posts_only or member.is_staff_in(space),
        )
        for space in await access.list_spaces(session, member)
        if not space.archived
    ]


@router.get("/community/posts")
async def list_posts(
    member: Reader,
    session: ReadSession,
    files: Files,
    space_id: UUID | None = None,
    view: Literal["all", "unanswered", "mine"] = "all",
    q: Annotated[str, Query(max_length=100)] = "",
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> FeedOut:
    """Posts the caller may see, latest activity first."""
    query = service.FeedFilter(space_id=space_id, view=view, search=q.strip())
    after = _decode(cursor) if cursor else None
    # One more than asked tells whether there is a next page.
    rows = await service.feed(session, member, query, limit=limit + 1, after=after)
    page = rows[:limit]
    # Pinned posts lead a space's first page, and are not repeated below on it.
    on_top: list[CommunityPost] = []
    if space_id is not None and view == "all" and not query.search:
        on_top = await service.pinned(session, member, space_id)
    top_ids = {post.id for post in on_top}
    return FeedOut(
        pinned=await _summaries(session, member, files, on_top if after is None else []),
        items=await _summaries(session, member, files, (p for p in page if p.id not in top_ids)),
        next_cursor=_encode(page[-1]) if len(rows) > limit else None,
    )


@router.get("/community/posts/{post_id}")
async def get_post(post_id: UUID, member: Reader, session: ReadSession, files: Files) -> PostOut:
    """One post with its comments."""
    post, space = await service.get_post(session, member, post_id)
    return await _post_out(session, member, files, post, space)


# --- Writing ---------------------------------------------------------------------------------
def _refs(pictures: list[ImageIn]) -> list[images.ImageRef]:
    """The images as the service takes them."""
    return [images.ImageRef(picture.id, picture.alt) for picture in pictures]


@router.post("/community/images", status_code=status.HTTP_201_CREATED)
async def start_image_upload(
    body: ImageUploadIn, member: Writer, request: Request, session: WriteSession, files: Files
) -> ImageUploadOut:
    """Ask where to upload one image for a post."""
    await _limit(request, member, "image", 40)
    image, ticket = await images.start_upload(
        session,
        files.storage,
        files.settings,
        member,
        content_type=body.content_type,
        size=body.size,
    )
    return ImageUploadOut(
        id=image.id, url=ticket.url, headers=ticket.headers, expires_at=ticket.expires_at
    )


@router.post("/community/posts", status_code=status.HTTP_201_CREATED)
async def create_post(
    body: PostIn, member: Writer, request: Request, session: WriteSession, files: Files
) -> CreatedOut:
    """Publish a discussion or a question."""
    await _limit(request, member, "post", 10)
    post = await service.create_post(session, member, **body.model_dump(exclude={"images"}))
    await images.set_images(session, files.storage, files.settings, post, _refs(body.images))
    return CreatedOut(id=post.id)


@router.put("/community/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def edit_post(
    post_id: UUID,
    body: PostEditIn,
    member: Writer,
    request: Request,
    session: WriteSession,
    files: Files,
) -> None:
    """Change your own post."""
    await _limit(request, member, "edit", 60)
    post = await service.edit_post(session, member, post_id, title=body.title, body=body.body)
    if body.images is not None:
        await images.set_images(session, files.storage, files.settings, post, _refs(body.images))


@router.delete("/community/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_post(
    post_id: UUID, user: CurrentUser, member: Remover, request: Request, session: WriteSession
) -> None:
    """Take down your own post; staff can take down any post of their space (audited)."""
    post = await service.remove_post(session, member, post_id)
    if post.removed_by == "staff":
        await audit(
            session,
            request,
            user,
            action="community.post_remove",
            target_type="community_post",
            # No text here: the log outlives an account, the taken-down row does not.
            target_id=post.id,
        )


@router.post("/community/posts/{post_id}/comments", status_code=status.HTTP_201_CREATED)
async def create_comment(
    post_id: UUID, body: CommentIn, member: Writer, request: Request, session: WriteSession
) -> CreatedOut:
    """Comment on a post, or reply to a comment."""
    await _limit(request, member, "comment", 60)
    comment, people = await service.add_comment(
        session, member, post_id, body=body.body, parent_id=body.parent_id
    )
    await notices.tell(session, member, comment, people)
    return CreatedOut(id=comment.id)


@router.put("/community/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def edit_comment(
    comment_id: UUID, body: CommentEditIn, member: Writer, request: Request, session: WriteSession
) -> None:
    """Change your own comment."""
    await _limit(request, member, "edit", 60)
    await service.edit_comment(session, member, comment_id, body=body.body)


@router.delete("/community/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    comment_id: UUID, user: CurrentUser, member: Remover, request: Request, session: WriteSession
) -> None:
    """Take down your own comment; staff can take down any comment of their space (audited)."""
    comment = await service.remove_comment(session, member, comment_id)
    if comment.removed_by == "staff":
        await audit(
            session,
            request,
            user,
            action="community.comment_remove",
            target_type="community_comment",
            # No text here: the log outlives an account, the taken-down row does not.
            target_id=comment.id,
            after={"post_id": str(comment.post_id)},
        )


@router.put("/community/posts/{post_id}/answer", status_code=status.HTTP_204_NO_CONTENT)
async def set_answer(post_id: UUID, body: AnswerIn, member: Writer, session: WriteSession) -> None:
    """Accept a comment as the answer to your question, or take it back."""
    accepted = await service.set_answer(session, member, post_id, body.comment_id)
    if accepted is not None:
        await notices.tell(session, member, accepted, {accepted.author_id: "answer"})


@router.patch("/community/posts/{post_id}/flags", status_code=status.HTTP_204_NO_CONTENT)
async def set_flags(
    post_id: UUID,
    body: FlagsIn,
    user: CurrentUser,
    member: Writer,
    request: Request,
    session: WriteSession,
) -> None:
    """Pin or lock a post; staff of its space (audited)."""
    post = await service.set_flags(
        session, member, post_id, is_pinned=body.pinned, is_locked=body.locked
    )
    await audit(
        session,
        request,
        user,
        action="community.post_flags",
        target_type="community_post",
        target_id=post.id,
        after=body.model_dump(exclude_none=True),
    )


# --- Likes -----------------------------------------------------------------------------------
@router.put("/community/posts/{post_id}/like")
async def like_post(
    post_id: UUID, member: Writer, request: Request, session: WriteSession
) -> LikesOut:
    """Like a post; safe to repeat."""
    await _limit(request, member, "like", 300)
    return LikesOut(like_count=await service.set_like(session, member, post_id=post_id, on=True))


@router.delete("/community/posts/{post_id}/like")
async def unlike_post(
    post_id: UUID, member: Remover, request: Request, session: WriteSession
) -> LikesOut:
    """Take a like back; safe to repeat."""
    await _limit(request, member, "like", 300)
    return LikesOut(like_count=await service.set_like(session, member, post_id=post_id, on=False))


@router.put("/community/comments/{comment_id}/like")
async def like_comment(
    comment_id: UUID, member: Writer, request: Request, session: WriteSession
) -> LikesOut:
    """Like a comment; safe to repeat."""
    await _limit(request, member, "like", 300)
    count = await service.set_like(session, member, comment_id=comment_id, on=True)
    return LikesOut(like_count=count)


@router.delete("/community/comments/{comment_id}/like")
async def unlike_comment(
    comment_id: UUID, member: Remover, request: Request, session: WriteSession
) -> LikesOut:
    """Take a like back; safe to repeat."""
    await _limit(request, member, "like", 300)
    count = await service.set_like(session, member, comment_id=comment_id, on=False)
    return LikesOut(like_count=count)


# --- Reports and suspensions (#358) ------------------------------------------------------------
def _target(body: TargetIn) -> moderation.Target:
    """The post or comment the request names."""
    return moderation.Target(post_id=body.post_id, comment_id=body.comment_id)


@router.post("/community/reports", status_code=status.HTTP_204_NO_CONTENT)
async def report_content(
    body: ReportIn, member: Writer, request: Request, session: WriteSession
) -> None:
    """Ask an admin to look at a post or comment; safe to repeat."""
    await _limit(request, member, "report", 20)
    await moderation.report(session, member, _target(body), reason=body.reason, note=body.note)


@router.get("/admin/community/reports")
async def admin_list_reports(
    admin: AdminUser, session: ReadSession, files: Files
) -> list[ReportedOut]:
    """What waits for a decision: hidden things first, then the most reported."""
    items = await moderation.queue(session)
    people = await get_user_contacts(
        session,
        {item.content.author_id for item in items}
        | {report.reporter_id for item in items for report in item.reports},
    )
    suspended = {row.user_id for row in await moderation.list_suspensions(session)}
    pictures = await images.of_posts(session, {i.post.id for i in items if i.comment is None})

    def name(user_id: UUID) -> str:
        """Admins see full names."""
        return people[user_id].full_name if user_id in people else ""

    return [
        ReportedOut(
            post_id=item.post.id,
            comment_id=item.comment.id if item.comment else None,
            post_title=item.post.title,
            body=item.content.body,
            images=files.show(pictures.get(item.post.id, []), mine=False)
            if item.comment is None
            else [],
            author_id=item.content.author_id,
            author_name=name(item.content.author_id),
            author_suspended=item.content.author_id in suspended,
            hidden=item.content.hidden_at is not None,
            created_at=item.content.created_at,
            reports=[
                ReportOut.model_validate(
                    {
                        "reason": report.reason,
                        "note": report.note,
                        "reporter_name": name(report.reporter_id),
                        "created_at": report.created_at,
                    }
                )
                for report in item.reports
            ],
        )
        for item in items
    ]


@router.post("/admin/community/reports/decide", status_code=status.HTTP_204_NO_CONTENT)
async def admin_decide_report(
    body: DecisionIn, admin: AdminUser, request: Request, session: WriteSession
) -> None:
    """Keep the reported thing, or take it down. Audited."""
    member = await access.get_member(session, admin.user_id, admin.role)
    target = _target(body)
    await moderation.decide(session, member, target, keep=body.keep)
    kind = "comment" if target.comment_id is not None else "post"
    await audit(
        session,
        request,
        admin,
        action="community.report_keep" if body.keep else f"community.{kind}_remove",
        target_type=f"community_{kind}",
        target_id=target.id,
    )


@router.get("/admin/community/suspensions")
async def admin_list_suspensions(_: AdminUser, session: ReadSession) -> list[SuspensionOut]:
    """Members who can't write now."""
    rows = await moderation.list_suspensions(session)
    people = await get_user_contacts(session, {row.user_id for row in rows})
    return [
        SuspensionOut(
            user_id=row.user_id,
            name=people[row.user_id].full_name,
            email=people[row.user_id].email,
            until=row.until,
            reason=row.reason,
            since=row.updated_at,
        )
        for row in rows
        if row.user_id in people
    ]


@router.put("/admin/community/members/{user_id}/suspension", status_code=status.HTTP_204_NO_CONTENT)
async def admin_suspend(
    user_id: UUID, body: SuspendIn, admin: AdminUser, request: Request, session: WriteSession
) -> None:
    """Stop a member from writing in the community; they still read. Audited."""
    until = await moderation.suspend(session, user_id, days=body.days, reason=body.reason)
    await audit(
        session,
        request,
        admin,
        action="community.suspend",
        target_type="user",
        target_id=user_id,
        after={"until": until.isoformat() if until else None},
    )


@router.delete(
    "/admin/community/members/{user_id}/suspension", status_code=status.HTTP_204_NO_CONTENT
)
async def admin_lift_suspension(
    user_id: UUID, admin: AdminUser, request: Request, session: WriteSession
) -> None:
    """Let a member write again; safe to repeat. Audited."""
    if await moderation.lift_suspension(session, user_id):
        await audit(
            session,
            request,
            admin,
            action="community.unsuspend",
            target_type="user",
            target_id=user_id,
        )


# --- Admin: spaces ---------------------------------------------------------------------------
def _space_out(space: CommunitySpace, posts: int) -> AdminSpaceOut:
    """One row of the admin list."""
    return AdminSpaceOut(
        id=space.id, post_count=posts, **{field: getattr(space, field) for field in SPACE_FIELDS}
    )


@router.get("/admin/community/spaces")
async def admin_list_spaces(_: AdminUser, session: ReadSession) -> list[AdminSpaceOut]:
    """Every space, closed ones too."""
    return [_space_out(space, posts) for space, posts in await spaces.list_all(session)]


@router.post("/admin/community/spaces", status_code=status.HTTP_201_CREATED)
async def admin_create_space(
    body: AdminSpaceIn, admin: AdminUser, request: Request, session: WriteSession
) -> AdminSpaceOut:
    """Add a space, for everyone or for one course. Audited."""
    space = await spaces.create(session, body.model_dump())
    await audit(
        session,
        request,
        admin,
        action="community.space_create",
        target_type="community_space",
        target_id=space.id,
        after=snapshot(space, SPACE_FIELDS),
    )
    return _space_out(space, 0)


@router.patch("/admin/community/spaces/{space_id}", status_code=status.HTTP_204_NO_CONTENT)
async def admin_update_space(
    space_id: UUID,
    body: AdminSpacePatch,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
) -> None:
    """Rename, move or close a space. Audited."""
    space = await spaces.get(session, space_id)
    old = snapshot(space, SPACE_FIELDS)
    for name, value in body.model_dump(exclude_unset=True).items():
        setattr(space, name, value)
    before, after = changed(old, snapshot(space, SPACE_FIELDS))
    if not after:
        return
    await session.flush()
    await audit(
        session,
        request,
        admin,
        action="community.space_update",
        target_type="community_space",
        target_id=space.id,
        before=before,
        after=after,
    )
