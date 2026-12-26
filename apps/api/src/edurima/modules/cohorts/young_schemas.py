"""Bodies for courses of ages 9 to 17: public pages and admin panel (#370)."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

from edurima.modules.cohorts.schemas import CohortSummaryOut, EarlyPriceOut, Money
from edurima.modules.learning.outline import OutlineLessonOut

Subject = Literal["programming", "ai"]
Age = Annotated[int, Field(ge=9, le=17)]
Line = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
UnitTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
UnitText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class YoungProfileBody(BaseModel):
    """Who the course is for, and what the student needs and builds."""

    subject: Subject
    # Both ages are included.
    age_min: Age
    age_max: Age
    # Also listed in the secondary school track.
    secondary: bool = False
    # Place in the lists: lowest first.
    position: int = Field(default=0, ge=0, le=1000)
    needs_en: Line = ""
    needs_ar: Line = ""
    project_en: Line = ""
    project_ar: Line = ""

    @model_validator(mode="after")
    def _ages_in_order(self) -> "YoungProfileBody":
        """The youngest age can't be above the oldest."""
        if self.age_min > self.age_max:
            raise ValueError("age_min is above age_max")
        return self


class UnitBody(BaseModel):
    """One unit of the curriculum."""

    title_en: UnitTitle
    title_ar: UnitTitle
    body_en: UnitText = ""
    body_ar: UnitText = ""


class UnitsIn(BaseModel):
    """The whole curriculum, in order."""

    units: Annotated[list[UnitBody], Field(max_length=60)]


class AdminYoungOut(BaseModel):
    """A course's young side in the admin panel."""

    # Null for an adults' course.
    profile: YoungProfileBody | None
    units: list[UnitBody]


class YoungCourseOut(BaseModel):
    """A course card in Edurima NextGen."""

    id: UUID
    slug: str
    # "live", "workshop" or "recorded".
    kind: str
    subject: Subject
    age_min: int
    age_max: int
    secondary: bool
    title_en: str
    title_ar: str
    summary_en: str
    summary_ar: str
    teaching_language: str
    unit_count: int
    # The cheapest open group's price, or the course's own.
    price: Money
    # Set while that price is an early one (#485).
    early: EarlyPriceOut | None
    # A place can be bought right now.
    available: bool


class YoungCourseDetailOut(YoungCourseOut):
    """The course page: everything a parent asks before buying."""

    description_en: str
    description_ar: str
    needs_en: str
    needs_ar: str
    project_en: str
    project_ar: str
    units: list[UnitBody]
    # Open, full and running groups, first to start first. Empty for a recorded course.
    groups: list[CohortSummaryOut]
    # A recorded course's lessons, in order; it is on sale once it has one (#403).
    lessons: list[OutlineLessonOut] = []
