"""What the community endpoints take and return (#356)."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints

PostKind = Literal["discussion", "question"]
ReportReason = Literal["spam", "abuse", "off_topic", "other"]
# One line, also when pasted from several: titles go into email subjects.
Title = Annotated[
    str,
    BeforeValidator(lambda value: " ".join(value.split()) if isinstance(value, str) else value),
    StringConstraints(min_length=5, max_length=150),
]
PostBody = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000)]
CommentBody = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5_000)
]


# --- Members ---------------------------------------------------------------------------------
class MeOut(BaseModel):
    """What the caller may do in the community."""

    suspended: bool
    # When the suspension ends; null while suspended means until an admin lifts it.
    suspended_until: datetime | None
    # Notices not read yet, at most 50.
    unread: int
    email_notices: bool


class MeIn(BaseModel):
    """The caller's settings."""

    email_notices: bool


class SpaceOut(BaseModel):
    """A space the caller sees."""

    id: UUID
    slug: str
    title_en: str
    title_ar: str
    description_en: str
    description_ar: str
    # Set for the space of a course.
    course_id: UUID | None
    # Whether the caller may write posts here (comments are open to all who see it).
    can_post: bool


class AuthorOut(BaseModel):
    """Who wrote it. Never an email, a phone or a student's full name."""

    # "Mona A." for students, the full name for staff; empty for a deleted account.
    name: str
    # Shown as a badge.
    staff: bool


class ImageOut(BaseModel):
    """An image of a post. Others see it once it is ready; its author sees every state."""

    id: UUID
    status: Literal["processing", "ready", "rejected"]
    # Works for a few minutes; only when ready.
    url: str | None
    alt: str
    width: int | None
    height: int | None


class PostSummaryOut(BaseModel):
    """A post in the feed."""

    id: UUID
    space_id: UUID
    kind: PostKind
    title: str
    # The start of the text.
    excerpt: str
    author: AuthorOut
    images: list[ImageOut]
    answered: bool
    pinned: bool
    locked: bool
    # Reported and waiting for an admin; only its author and staff get it.
    hidden: bool
    comment_count: int
    like_count: int
    liked: bool
    created_at: datetime
    last_activity_at: datetime


class FeedOut(BaseModel):
    """One page of the feed."""

    # Only on the first page of one space without a filter.
    pinned: list[PostSummaryOut]
    items: list[PostSummaryOut]
    next_cursor: str | None


class CommentOut(BaseModel):
    """A comment, or the place of a removed one that still has replies."""

    id: UUID
    parent_id: UUID | None
    # Both empty when removed, or hidden from the caller.
    author: AuthorOut | None
    body: str
    removed: bool
    # Reported and waiting for an admin.
    hidden: bool
    is_answer: bool
    like_count: int
    liked: bool
    created_at: datetime
    edited_at: datetime | None
    # The caller wrote it.
    mine: bool
    can_edit: bool
    can_delete: bool


class PostOut(PostSummaryOut):
    """A post with its full text and what the caller may do."""

    body: str
    edited_at: datetime | None
    # The caller wrote it.
    mine: bool
    can_edit: bool
    can_delete: bool
    can_accept: bool
    # Pin and lock.
    can_moderate: bool
    comments: list[CommentOut]


class ImageUploadIn(BaseModel):
    """The file the browser is about to send."""

    content_type: Annotated[str, Field(max_length=100)]
    size: int = Field(ge=1)


class ImageUploadOut(BaseModel):
    """Where to ``PUT`` the file; the id then goes into the post."""

    id: UUID
    url: str
    headers: dict[str, str]
    expires_at: datetime


class ImageIn(BaseModel):
    """An uploaded image and what it shows."""

    id: UUID
    alt: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""


class PostIn(BaseModel):
    """A new post."""

    space_id: UUID
    kind: PostKind
    title: Title
    body: PostBody
    images: list[ImageIn] = Field(default_factory=list, max_length=4)


class PostEditIn(BaseModel):
    """The author's new text."""

    title: Title
    body: PostBody
    # The full new list; left out, the images stay.
    images: list[ImageIn] | None = Field(default=None, max_length=4)


class CommentIn(BaseModel):
    """A new comment, or a reply when ``parent_id`` is set."""

    body: CommentBody
    parent_id: UUID | None = None


class CommentEditIn(BaseModel):
    """The author's new text."""

    body: CommentBody


class CreatedOut(BaseModel):
    """The id of what was written."""

    id: UUID


class AnswerIn(BaseModel):
    """The accepted comment; null takes the answer back."""

    comment_id: UUID | None


class FlagsIn(BaseModel):
    """What staff change; the fields left out stay."""

    pinned: bool | None = None
    locked: bool | None = None


class LikesOut(BaseModel):
    """The count after a like or unlike."""

    like_count: int


class NoticeOut(BaseModel):
    """Something that happened to the caller's post or comment."""

    id: UUID
    # comment: on your post. reply: to your comment. answer: yours was accepted.
    kind: Literal["comment", "reply", "answer"]
    post_id: UUID
    post_title: str
    comment_id: UUID
    actor: AuthorOut
    read: bool
    created_at: datetime


class NoticesReadIn(BaseModel):
    """Which notices were read; without a post, all of them."""

    post_id: UUID | None = None


class TargetIn(BaseModel):
    """A post or a comment: exactly one of the two."""

    post_id: UUID | None = None
    comment_id: UUID | None = None


class ReportIn(TargetIn):
    """Why the member thinks an admin should look."""

    reason: ReportReason
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


# --- Admin: reports and suspensions (#358) -----------------------------------------------------
class ReportOut(BaseModel):
    """One report in the queue."""

    reason: ReportReason
    note: str
    reporter_name: str
    created_at: datetime


class ReportedOut(BaseModel):
    """A reported post or comment, with all its open reports."""

    post_id: UUID
    # Set when a comment was reported.
    comment_id: UUID | None
    post_title: str
    body: str
    images: list[ImageOut]
    author_id: UUID
    author_name: str
    author_suspended: bool
    hidden: bool
    created_at: datetime
    reports: list[ReportOut]


class DecisionIn(TargetIn):
    """Keep it, or take it down."""

    keep: bool


class SuspendIn(BaseModel):
    """For how long, and a note for other admins."""

    # Null: until an admin lifts it.
    days: int | None = Field(ge=1, le=365)
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


class SuspensionOut(BaseModel):
    """A suspended member."""

    user_id: UUID
    name: str
    email: str
    until: datetime | None
    reason: str
    # When it was set or last changed.
    since: datetime


# --- Admin: spaces ---------------------------------------------------------------------------
Slug = Annotated[str, Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
SpaceTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
SpaceText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]


class AdminSpaceIn(BaseModel):
    """A new space."""

    slug: Slug
    title_en: SpaceTitle
    title_ar: SpaceTitle
    description_en: SpaceText = ""
    description_ar: SpaceText = ""
    # Only people with this course see the space. Fixed once created, so posts
    # written for one course can never open to another one's students.
    course_id: UUID | None = None
    staff_posts_only: bool = False
    position: int = Field(default=0, ge=0, le=1000)


class AdminSpacePatch(BaseModel):
    """Fields to change; the ones left out stay."""

    title_en: SpaceTitle = ""
    title_ar: SpaceTitle = ""
    description_en: SpaceText = ""
    description_ar: SpaceText = ""
    staff_posts_only: bool = False
    position: int = Field(default=0, ge=0, le=1000)
    archived: bool = False


class AdminSpaceOut(BaseModel):
    """A space in the admin list."""

    id: UUID
    slug: str
    title_en: str
    title_ar: str
    description_en: str
    description_ar: str
    course_id: UUID | None
    staff_posts_only: bool
    position: int
    archived: bool
    post_count: int
