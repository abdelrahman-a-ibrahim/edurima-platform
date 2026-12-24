"""Request and response bodies for series of courses (#324), and the public badge (#325)."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

# The same limits as a course: the texts appear on the same kind of pages.
Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=3, max_length=80)]
Name = Annotated[str, Field(min_length=1, max_length=160)]
Summary = Annotated[str, Field(max_length=300)]
Description = Annotated[str, Field(max_length=20_000)]
Level = Annotated[str, Field(max_length=80)]
Money = Annotated[int, Field(ge=0, le=100_000_000)]


class SeriesBadgeOut(BaseModel):
    """Where a course sits in its series, e.g. "Level 1" of "Kubernetes" (#325)."""

    slug: str
    title_en: str
    title_ar: str
    # Empty when the course has no level name.
    level_en: str
    level_ar: str


class AdminSeriesIn(BaseModel):
    """A new series (always a draft); prices in minor units (piasters / cents)."""

    slug: Slug
    title_en: Name
    title_ar: Name
    summary_en: Summary = ""
    summary_ar: Summary = ""
    description_en: Description = ""
    description_ar: Description = ""
    price_egp_minor: Money
    price_usd_minor: Money


class AdminSeriesPatch(BaseModel):
    """Changes to a series; omitted and null fields stay as they are."""

    slug: Slug | None = None
    title_en: Name | None = None
    title_ar: Name | None = None
    summary_en: Summary | None = None
    summary_ar: Summary | None = None
    description_en: Description | None = None
    description_ar: Description | None = None
    price_egp_minor: Money | None = None
    price_usd_minor: Money | None = None
    status: Literal["draft", "published", "archived"] | None = None


class AdminSeriesPlaceIn(BaseModel):
    """A course to put in the series, with an optional level name."""

    course_id: UUID
    level_en: Level = ""
    level_ar: Level = ""


class AdminSeriesCoursesIn(BaseModel):
    """All courses of the series, in order."""

    courses: Annotated[list[AdminSeriesPlaceIn], Field(max_length=50)]


class AdminSeriesCourseOut(BaseModel):
    """A course in a series, with its own price."""

    course_id: UUID
    kind: str
    status: str
    title_en: str
    title_ar: str
    price_egp_minor: int
    price_usd_minor: int
    level_en: str
    level_ar: str


class AdminSeriesOut(BaseModel):
    """A series with its courses in order."""

    id: UUID
    slug: str
    status: str
    # False while a published series is hidden because a course is not published.
    on_sale: bool
    title_en: str
    title_ar: str
    summary_en: str
    summary_ar: str
    description_en: str
    description_ar: str
    price_egp_minor: int
    price_usd_minor: int
    courses: list[AdminSeriesCourseOut]
