"""Bodies of the games endpoints (#406)."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

Subject = Literal["programming", "ai"]
Age = Annotated[int, Field(ge=9, le=17)]
Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=3, max_length=80)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
Summary = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
How = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class GameOut(BaseModel):
    """A game's card."""

    id: UUID
    slug: str
    subject: Subject
    age_min: int
    age_max: int
    secondary: bool
    title_en: str
    title_ar: str
    summary_en: str
    summary_ar: str


class GameDetailOut(GameOut):
    """The page of one game."""

    how_en: str
    how_ar: str
    # Changes with every new file: part of the play address, so nobody gets an old copy.
    version: str


class GameIn(BaseModel):
    """The whole game, as the admin's form holds it."""

    slug: Slug
    subject: Subject
    # Both ages are included.
    age_min: Age
    age_max: Age
    secondary: bool = False
    # Place in the lists: lowest first.
    position: int = Field(default=0, ge=0, le=1000)
    title_en: Title
    title_ar: Title
    summary_en: Summary = ""
    summary_ar: Summary = ""
    how_en: How = ""
    how_ar: How = ""
    published: bool = False

    @model_validator(mode="after")
    def _ages_in_order(self) -> "GameIn":
        """The youngest age can't be above the oldest."""
        if self.age_min > self.age_max:
            raise ValueError("age_min is above age_max")
        return self


class AdminGameOut(GameIn):
    """A game in the admin panel."""

    id: UUID
    # Empty until a file is uploaded.
    file_name: str
    file_bytes: int
    version: str
