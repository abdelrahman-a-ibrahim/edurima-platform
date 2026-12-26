"""Reviews of courses (#458): write one, take it back, read them, publish or hide."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import AppSettings, CurrentUser, Principal, require_role
from edurima.modules.reviews import service
from edurima.modules.reviews.models import ReviewStatus
from edurima.modules.reviews.schemas import (
    AdminReviewOut,
    CourseReviewsOut,
    DecisionIn,
    ReviewableOut,
    ReviewIn,
)

router = APIRouter(tags=["reviews"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]


@router.get("/catalog/courses/{slug}/reviews")
async def course_reviews(slug: str, session: ReadSession) -> CourseReviewsOut:
    """Published reviews of a course and how many are not shown. Public."""
    return await service.of_course(session, slug)


@router.get("/me/reviews")
async def my_reviews(
    user: CurrentUser, session: ReadSession, settings: AppSettings
) -> list[ReviewableOut]:
    """Courses the caller or a child of theirs finished, with the review if there is one."""
    return await service.reviewable(session, settings, user.user_id)


@router.put("/me/reviews/{course_id}")
async def write_review(
    course_id: UUID,
    body: ReviewIn,
    user: CurrentUser,
    session: WriteSession,
    settings: AppSettings,
    child_id: UUID | None = None,
) -> list[ReviewableOut]:
    """Write a review or change it; it shows once an admin has read it."""
    await service.write(session, settings, user.user_id, course_id, child_id, body)
    return await service.reviewable(session, settings, user.user_id)


@router.delete("/me/reviews/{course_id}", status_code=status.HTTP_200_OK)
async def take_review_back(
    course_id: UUID,
    user: CurrentUser,
    session: WriteSession,
    settings: AppSettings,
    child_id: UUID | None = None,
) -> list[ReviewableOut]:
    """Delete the review, at any time."""
    await service.take_back(session, user.user_id, course_id, child_id)
    return await service.reviewable(session, settings, user.user_id)


@router.get("/admin/reviews", tags=["admin"])
async def admin_reviews(
    _: AdminUser, session: ReadSession, status: ReviewStatus = "waiting"
) -> list[AdminReviewOut]:
    """Reviews to read, published or hidden. Admin only."""
    return await service.list_for_admin(session, status)


@router.put("/admin/reviews/{review_id}/decision", tags=["admin"])
async def decide_review(
    review_id: UUID, body: DecisionIn, admin: AdminUser, request: Request, session: WriteSession
) -> AdminReviewOut:
    """Publish a review, or hide it with a reason; audited. The text can't be changed."""
    row, before = await service.decide(session, review_id, body)
    await audit(
        session,
        request,
        admin,
        action="review.publish" if body.status == "published" else "review.hide",
        target_type="review",
        target_id=review_id,
        before={"status": before},
        after={
            "course": row.course_title_en,
            "rating": row.rating,
            "status": row.status,
            "reason": row.hidden_reason,
        },
    )
    return row
