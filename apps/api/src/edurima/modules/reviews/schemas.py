"""What the review endpoints take and return (#458)."""

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

from edurima.modules.reviews.models import HiddenReason, ReviewStatus, ShownName


class ReviewIn(BaseModel):
    """A review to write, or its new text."""

    rating: int = Field(ge=1, le=5)
    text: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=3, max_length=1500, pattern=r"^[^\x00]+$"
        ),
    ]
    shown_name: ShownName
    # "I agree that Edurima shows this to everybody." Without it nothing is saved.
    consent: Literal[True]


class MyReviewOut(BaseModel):
    """What the caller wrote, and where it stands."""

    rating: int
    text: str
    shown_name: ShownName
    status: ReviewStatus
    hidden_reason: HiddenReason | None


class ReviewableOut(BaseModel):
    """A course the caller, or their child, finished or reviewed."""

    course_id: UUID
    title_en: str
    title_ar: str
    # The child it is about; null: the caller.
    child_id: UUID | None
    child_name: str
    review: MyReviewOut | None


class PublicReviewOut(BaseModel):
    """One published review as every visitor sees it."""

    id: UUID
    rating: int
    text: str
    # Empty: no name.
    name: str
    # Written by the guardian of a student aged 9 to 17.
    by_guardian: bool
    # Only the month: the day could say who it was.
    month: str


class CourseReviewsOut(BaseModel):
    """The published reviews of a course, and what is not shown."""

    published: int
    # Of every published review; null until ``needed`` of them.
    average: float | None
    needed: int
    # Not shown because an admin hid them, or has not read them yet.
    hidden: int
    waiting: int
    # The newest ones.
    reviews: list[PublicReviewOut]


class AdminReviewOut(BaseModel):
    """One review for admins, with who wrote it."""

    id: UUID
    course_title_en: str
    course_title_ar: str
    user_id: UUID
    student: str
    by_guardian: bool
    rating: int
    text: str
    shown_name: ShownName
    status: ReviewStatus
    hidden_reason: HiddenReason | None
    updated_at: datetime


class DecisionIn(BaseModel):
    """Publish a review, or hide it and say why."""

    status: Literal["published", "hidden"]
    reason: HiddenReason | None = None
    # ``updated_at`` of the text they read.
    seen: datetime

    @model_validator(mode="after")
    def _reason_when_hidden(self) -> Self:
        """A reason goes with hiding, and only with hiding."""
        if (self.status == "hidden") != (self.reason is not None):
            raise ValueError("Give a reason when hiding, and only then.")
        return self
