"""Bodies of the family endpoints (#373)."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from edurima.modules.auth.schemas import PASSWORD_MAX_LENGTH, USERNAME, PasswordField

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Username = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_lower=True, pattern=f"^{USERNAME.pattern}$"),
]


class RulesOut(BaseModel):
    """What the pages need to say about ages (public)."""

    # Under this age a guardian has to agree before the account works.
    consent_age: int
    youngest: int
    oldest: int
    # The consent text the server accepts now.
    consent_version: str


class ConsentIn(BaseModel):
    """The guardian ticked the consent text shown on the page."""

    version: str = Field(max_length=20)
    locale: Literal["en", "ar"]


class ChildIn(BaseModel):
    """A new child."""

    full_name: Name
    birth_date: date
    username: Username
    password: str = PasswordField
    # Needed under the consent age.
    consent: ConsentIn | None = None


class ChildPatch(BaseModel):
    """Corrections; only what is sent changes."""

    full_name: Name = ""
    birth_date: date = date.min


class BirthDateIn(BaseModel):
    """The caller's own date of birth."""

    birth_date: date


class ChildPasswordIn(BaseModel):
    """A new password for the child."""

    new_password: str = PasswordField


class ChildDeleteIn(BaseModel):
    """The guardian's own password: deleting can't be undone."""

    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class ChildOut(BaseModel):
    """A child, for their guardian."""

    id: UUID
    full_name: str
    username: str
    birth_date: date
    age: int
    # From 18 the student decides: the guardian can only set a new password (#412).
    adult: bool
    # False means the child can't log in until the guardian agrees.
    active: bool
    # The guardian's agreement in force, if any.
    consent_at: datetime | None


class HandoverOut(BaseModel):
    """Whether the caller can make the account their own (#412)."""

    available: bool


class HandoverIn(BaseModel):
    """The address the student wants for the account, with today's password."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class AdminYoungStudentOut(BaseModel):
    """A row of the admin list."""

    id: UUID
    full_name: str
    username: str | None
    # The guardian's email, or the student's own from the consent age on.
    email: str
    managed: bool
    age: int
    active: bool
    consent_at: datetime | None
    consent_version: str | None
