"""Personal data held by ``community`` (#356): what a member wrote and liked."""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.community import images
from edurima.modules.community.models import (
    CommunityComment,
    CommunityImage,
    CommunityLike,
    CommunityNotice,
    CommunityPost,
    CommunityPreference,
    CommunityReport,
    CommunitySuspension,
)

POST_FIELDS = ("id", "kind", "title", "body", "created_at", "edited_at", "removed_at")
COMMENT_FIELDS = ("id", "post_id", "body", "created_at", "edited_at", "removed_at")


@personal_data_exporter("community_posts")
async def export_posts(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every post of the user, removed ones too, oldest first."""
    rows = await session.scalars(
        select(CommunityPost)
        .where(CommunityPost.tenant_id == current_tenant(), CommunityPost.author_id == user_id)
        .order_by(CommunityPost.id)
    )
    return rows_to_json(list(rows), POST_FIELDS)


@personal_data_exporter("community_comments")
async def export_comments(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every comment of the user, removed ones too, oldest first."""
    rows = await session.scalars(
        select(CommunityComment)
        .where(
            CommunityComment.tenant_id == current_tenant(), CommunityComment.author_id == user_id
        )
        .order_by(CommunityComment.id)
    )
    return rows_to_json(list(rows), COMMENT_FIELDS)


@personal_data_exporter("community_likes")
async def export_likes(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """What the user likes, oldest first."""
    rows = await session.scalars(
        select(CommunityLike)
        .where(CommunityLike.tenant_id == current_tenant(), CommunityLike.user_id == user_id)
        .order_by(CommunityLike.id)
    )
    return rows_to_json(list(rows), ("post_id", "comment_id", "created_at"))


@personal_data_exporter("community_images")
async def export_images(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """The images the user added to posts, oldest first."""
    rows = await session.scalars(
        select(CommunityImage)
        .where(CommunityImage.tenant_id == current_tenant(), CommunityImage.author_id == user_id)
        .order_by(CommunityImage.id)
    )
    return rows_to_json(list(rows), ("id", "post_id", "alt", "status", "created_at"))


@personal_data_exporter("community_reports")
async def export_reports(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """The reports the user sent, oldest first."""
    rows = await session.scalars(
        select(CommunityReport)
        .where(
            CommunityReport.tenant_id == current_tenant(), CommunityReport.reporter_id == user_id
        )
        .order_by(CommunityReport.id)
    )
    return rows_to_json(list(rows), ("post_id", "comment_id", "reason", "note", "created_at"))


@personal_data_exporter("community_suspension")
async def export_suspension(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """The user's suspension, if there is one."""
    rows = await session.scalars(
        select(CommunitySuspension).where(
            CommunitySuspension.tenant_id == current_tenant(),
            CommunitySuspension.user_id == user_id,
        )
    )
    return rows_to_json(list(rows), ("until", "reason", "created_at"))


@personal_data_exporter("community_notices")
async def export_notices(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """What the user was told about, oldest first."""
    rows = await session.scalars(
        select(CommunityNotice)
        .where(CommunityNotice.tenant_id == current_tenant(), CommunityNotice.user_id == user_id)
        .order_by(CommunityNotice.id)
    )
    return rows_to_json(
        list(rows), ("kind", "post_id", "comment_id", "created_at", "read_at", "emailed_at")
    )


@personal_data_eraser("community")
async def erase_community(session: AsyncSession, user_id: UUID) -> None:
    """Empty and take down what the user wrote, and forget their likes.

    The rows stay without any text, so replies by other people keep their place
    under a removed comment. A removed post takes its comments out of view.
    """
    tenant = current_tenant()
    await images.forget_member(session, user_id)
    for table, person in (
        (CommunityNotice, CommunityNotice.user_id),
        (CommunityNotice, CommunityNotice.actor_id),
        (CommunityPreference, CommunityPreference.user_id),
        (CommunityReport, CommunityReport.reporter_id),
        (CommunitySuspension, CommunitySuspension.user_id),
    ):
        await session.execute(delete(table).where(table.tenant_id == tenant, person == user_id))
    # Likes first, with the counts they were part of.
    for target, column in (
        (CommunityPost, CommunityLike.post_id),
        (CommunityComment, CommunityLike.comment_id),
    ):
        mine = select(column).where(
            CommunityLike.tenant_id == tenant, CommunityLike.user_id == user_id, column.is_not(None)
        )
        await session.execute(
            update(target)
            .where(target.tenant_id == tenant, target.id.in_(mine))
            .values(like_count=target.like_count - 1)
            .execution_options(synchronize_session=False)
        )
    await session.execute(
        delete(CommunityLike).where(
            CommunityLike.tenant_id == tenant, CommunityLike.user_id == user_id
        )
    )

    # Comments: fix the counts of the posts they were on, then empty them.
    removed = (
        select(CommunityComment.post_id, func.count().label("n"))
        .where(
            CommunityComment.tenant_id == tenant,
            CommunityComment.author_id == user_id,
            CommunityComment.removed_at.is_(None),
        )
        .group_by(CommunityComment.post_id)
        .subquery()
    )
    await session.execute(
        update(CommunityPost)
        .where(CommunityPost.tenant_id == tenant, CommunityPost.id == removed.c.post_id)
        .values(comment_count=CommunityPost.comment_count - removed.c.n)
        .execution_options(synchronize_session=False)
    )
    own_comments = select(CommunityComment.id).where(
        CommunityComment.tenant_id == tenant, CommunityComment.author_id == user_id
    )
    await session.execute(
        update(CommunityPost)
        .where(CommunityPost.tenant_id == tenant, CommunityPost.answer_id.in_(own_comments))
        .values(answer_id=None)
        .execution_options(synchronize_session=False)
    )
    for model, values in (
        (CommunityComment, {"body": ""}),
        (CommunityPost, {"title": "", "body": "", "pinned": False}),
    ):
        await session.execute(
            update(model)
            .where(model.tenant_id == tenant, model.author_id == user_id)
            .values(
                **values,
                removed_at=func.coalesce(model.removed_at, func.now()),
                removed_by=func.coalesce(model.removed_by, "author"),
            )
            .execution_options(synchronize_session=False)
        )
