"""Request and response bodies of the leads endpoints."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, EmailStr, Field

LeadKind = Literal[
    "consultation",
    "infra_review",
    "team_training",
    "platform_access",
    "curriculum",
    "teacher_training",
    "question",
]
OrgType = Literal["school", "university", "company"]
LeadStatus = Literal["new", "contacted", "closed"]
# Who wrote: an organisation about our services, or anybody from the help page.
LeadSource = Literal["organisations", "questions"]


def _one_line(value: object) -> object:
    """Collapse any run of spaces or line breaks (this text goes into an email subject)."""
    return " ".join(value.split()) if isinstance(value, str) else value


def _empty_is_none(value: object) -> object:
    """An optional field left blank in the form means "not given"."""
    return _one_line(value) or None


OptionalLine = BeforeValidator(_empty_is_none)


# Digits with the usual separators, so any country's way of writing it works.
PHONE = r"^\+?[0-9 ()\-]{6,31}$"


class LeadIn(BaseModel):
    """The form on the pages for schools, universities and companies, and on the help page."""

    kind: LeadKind
    name: Annotated[str, BeforeValidator(_one_line), Field(min_length=1, max_length=120)]
    email: EmailStr
    company: Annotated[Annotated[str, Field(max_length=120)] | None, OptionalLine] = None
    phone: Annotated[Annotated[str, Field(pattern=PHONE)] | None, OptionalLine] = None
    org_type: OrgType | None = None
    team_size: int | None = Field(default=None, ge=1, le=10_000)
    students: int | None = Field(default=None, ge=1, le=1_000_000)
    grades: Annotated[Annotated[str, Field(max_length=120)] | None, OptionalLine] = None
    message: str = Field(min_length=10, max_length=4000)
    locale: Literal["en", "ar"] = "ar"
    # A trap: the form hides this field, so only a bot fills it in.
    website: str = Field(default="", max_length=300)


class LeadReceivedOut(BaseModel):
    """The same answer for every accepted form."""

    status: Literal["received"] = "received"


class LeadOut(BaseModel):
    """One request, for the admin page."""

    id: UUID
    created_at: datetime
    kind: LeadKind
    status: LeadStatus
    name: str
    email: str
    company: str | None
    phone: str | None
    org_type: OrgType | None
    team_size: int | None
    students: int | None
    grades: str | None
    message: str
    locale: str


class LeadPatch(BaseModel):
    """Move a request to another status."""

    status: LeadStatus
