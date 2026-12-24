"""Community tables.

Spaces, posts, comments and likes (#356), images (#357), reports and suspensions (#358),
notices (#359).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

POST_KINDS = ("discussion", "question")
# Who took a post or comment down; the rows stay until the account is deleted.
REMOVERS = ("author", "staff")
# comment: on your post. reply: to your comment. answer: your comment was accepted.
NOTICE_KINDS = ("comment", "reply", "answer")
REPORT_REASONS = ("spam", "abuse", "off_topic", "other")
# uploading: the browser has a ticket. processing: on a post, waits for the worker.
# ready: a clean copy exists. rejected: infected or not an image; the file is gone.
IMAGE_STATUSES = ("uploading", "processing", "ready", "rejected")

# What the search looks through. "simple" splits words without a language, so it
# works for Arabic and English alike. Written the way PostgreSQL prints it, so that
# `alembic check` sees no difference. The query must use this same expression.
SEARCH_VECTOR = "to_tsvector('simple'::regconfig, (title::text || ' '::text) || body)"


class CommunitySpace(IdMixin, TimestampMixin, TenantMixin, Base):
    """A place for posts: open to every account, or only to people with one course."""

    __tablename__ = "community_spaces"
    __table_args__ = (
        UniqueConstraint("tenant_id", "slug"),
        # One space per course.
        UniqueConstraint("tenant_id", "course_id"),
    )

    slug: Mapped[str] = mapped_column(String(80))
    title_en: Mapped[str] = mapped_column(String(80))
    title_ar: Mapped[str] = mapped_column(String(80))
    description_en: Mapped[str] = mapped_column(String(300), default="")
    description_ar: Mapped[str] = mapped_column(String(300), default="")
    # Set: only people with this course (and staff) know the space exists.
    course_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("courses.id", ondelete="RESTRICT")
    )
    # Announcements: staff write posts, members comment.
    staff_posts_only: Mapped[bool] = mapped_column(default=False)
    position: Mapped[int] = mapped_column(Integer, default=0)
    # Closed spaces disappear for members; nothing is deleted.
    archived: Mapped[bool] = mapped_column(default=False)


class CommunityPost(IdMixin, TimestampMixin, TenantMixin, Base):
    """A discussion or a question, in plain text."""

    __tablename__ = "community_posts"
    __table_args__ = (
        one_of("kind", POST_KINDS, "kind"),
        one_of("removed_by", REMOVERS, "removed_by"),
        CheckConstraint("comment_count >= 0 AND like_count >= 0", name="counts_non_negative"),
        # The feed of a space: latest activity first.
        Index("ix_community_posts_feed", "space_id", "last_activity_at", "id"),
        Index("ix_community_posts_search", text(SEARCH_VECTOR), postgresql_using="gin"),
    )

    space_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("community_spaces.id", ondelete="RESTRICT")
    )
    author_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(150))
    body: Mapped[str] = mapped_column(Text)
    # The accepted answer of a question. No foreign key (posts and comments would
    # point at each other); removing the comment clears it.
    answer_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    pinned: Mapped[bool] = mapped_column(default=False)
    # Locked: readable, no new comments or edits.
    locked: Mapped[bool] = mapped_column(default=False)
    # Counted here, so the feed needs no counting query.
    comment_count: Mapped[int] = mapped_column(Integer, default=0)
    like_count: Mapped[int] = mapped_column(Integer, default=0)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_by: Mapped[str | None] = mapped_column(String(16))
    # Reported by several members: only the author and staff see it until an admin decides.
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CommunityComment(IdMixin, TimestampMixin, TenantMixin, Base):
    """A comment on a post, or a reply to a comment (one level)."""

    __tablename__ = "community_comments"
    __table_args__ = (
        one_of("removed_by", REMOVERS, "removed_by"),
        CheckConstraint("like_count >= 0", name="likes_non_negative"),
        # A post's comments in time order (UUIDv7).
        Index("ix_community_comments_post_id_id", "post_id", "id"),
    )

    post_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("community_posts.id", ondelete="CASCADE")
    )
    # The top-level comment this one replies to.
    parent_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("community_comments.id", ondelete="CASCADE")
    )
    author_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    body: Mapped[str] = mapped_column(Text)
    like_count: Mapped[int] = mapped_column(Integer, default=0)
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_by: Mapped[str | None] = mapped_column(String(16))
    # Reported by several members: only the author and staff see it until an admin decides.
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CommunityLike(IdMixin, TimestampMixin, TenantMixin, Base):
    """One member's like of one post or one comment."""

    __tablename__ = "community_likes"
    __table_args__ = (
        CheckConstraint("(post_id IS NULL) <> (comment_id IS NULL)", name="one_target"),
        # NULLs are distinct in PostgreSQL, so each rule only sees its own kind.
        UniqueConstraint("user_id", "post_id"),
        UniqueConstraint("user_id", "comment_id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    post_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("community_posts.id", ondelete="CASCADE"), index=True
    )
    comment_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("community_comments.id", ondelete="CASCADE"), index=True
    )


class CommunityImage(IdMixin, TimestampMixin, TenantMixin, Base):
    """An image in a post. Only the clean copy made by the worker is ever shown."""

    __tablename__ = "community_images"
    __table_args__ = (
        one_of("status", IMAGE_STATUSES, "status"),
        # The hourly clean-up looks for images without a post.
        Index("ix_community_images_unused", "updated_at", postgresql_where=text("post_id IS NULL")),
    )

    author_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # Empty until the post is published, and again when an edit drops the image.
    post_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("community_posts.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="uploading")
    # What the image shows, for people who can't see it.
    alt: Mapped[str] = mapped_column(String(200), default="")
    # Of the clean copy, so the page keeps its place while loading.
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)


class CommunityReport(IdMixin, TimestampMixin, TenantMixin, Base):
    """One member's report of one post or one comment."""

    __tablename__ = "community_reports"
    __table_args__ = (
        one_of("reason", REPORT_REASONS, "reason"),
        CheckConstraint("(post_id IS NULL) <> (comment_id IS NULL)", name="one_target"),
        # Once per member, also after an admin decided: nobody can insist.
        UniqueConstraint("reporter_id", "post_id"),
        UniqueConstraint("reporter_id", "comment_id"),
        # The admin's queue.
        Index("ix_community_reports_open", "id", postgresql_where=text("decided_at IS NULL")),
    )

    reporter_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    post_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("community_posts.id", ondelete="CASCADE"), index=True
    )
    comment_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("community_comments.id", ondelete="CASCADE"), index=True
    )
    reason: Mapped[str] = mapped_column(String(16))
    note: Mapped[str] = mapped_column(String(300), default="")
    # When an admin kept or removed the target.
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CommunitySuspension(IdMixin, TimestampMixin, TenantMixin, Base):
    """A member who may read but not write. Lifting it deletes the row; the audit log remembers."""

    __tablename__ = "community_suspensions"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id"),)

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    # None: until an admin lifts it.
    until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # For admins; the member never sees it.
    reason: Mapped[str] = mapped_column(String(300), default="")


class CommunityNotice(IdMixin, TimestampMixin, TenantMixin, Base):
    """Something that happened to a member's post or comment."""

    __tablename__ = "community_notices"
    __table_args__ = (
        one_of("kind", NOTICE_KINDS, "kind"),
        # Accepting, undoing and accepting again tells the author once.
        UniqueConstraint("user_id", "comment_id", "kind"),
        # The member's list, latest first.
        Index("ix_community_notices_user_id_id", "user_id", "id"),
    )

    # Who is told.
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(String(16))
    post_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("community_posts.id", ondelete="CASCADE"), index=True
    )
    # The new comment, or the accepted one.
    comment_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("community_comments.id", ondelete="CASCADE"), index=True
    )
    # Who did it.
    actor_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    emailed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CommunityPreference(IdMixin, TimestampMixin, TenantMixin, Base):
    """What a member chose; no row means the defaults."""

    __tablename__ = "community_preferences"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id"),)

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    email_notices: Mapped[bool] = mapped_column(default=True)
