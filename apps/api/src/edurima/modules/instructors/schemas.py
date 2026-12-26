"""Shapes of instructor profiles (#466). Public ones never hold an email or an account id."""

from datetime import date, datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, StringConstraints, model_validator

from edurima.modules.auth.schemas import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH
from edurima.modules.instructors.models import ApplicationStatus, PhotoStatus
from edurima.modules.terms.service import TermsIn

Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=2, max_length=80, pattern=r"^[^\x00-\x1f<>]+$"
    ),
]
Headline = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=5, max_length=140, pattern=r"^[^\x00-\x1f]+$"
    ),
]
Bio = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=20, max_length=3000, pattern=r"^[^\x00]+$"),
]

LinkKind = Literal["linkedin", "github", "youtube", "website"]
# A link that says LinkedIn goes to LinkedIn.
HOSTS = {
    "linkedin": ("linkedin.com",),
    "github": ("github.com",),
    "youtube": ("youtube.com", "youtu.be"),
}


class Link(BaseModel):
    """One link of the profile."""

    kind: LinkKind
    url: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, max_length=300, pattern=r"^https://[^\s\x00-\x1f\\@]+$"
        ),
    ]

    @model_validator(mode="after")
    def _right_site(self) -> "Link":
        """Refuse a link to another site than its name says."""
        try:
            host = (urlsplit(self.url).hostname or "").lower()
        except ValueError as exc:
            raise ValueError("not an address") from exc
        allowed = HOSTS.get(self.kind)
        if "." not in host or (
            allowed and not any(host == h or host.endswith(f".{h}") for h in allowed)
        ):
            raise ValueError(f"not a {self.kind} address")
        return self


class ProfileText(BaseModel):
    """What the instructor writes, in both languages. Plain text."""

    name_en: Name
    name_ar: Name
    headline_en: Headline
    headline_ar: Headline
    bio_en: Bio
    bio_ar: Bio
    links: list[Link] = Field(default=[], max_length=4)


class MyProfileOut(BaseModel):
    """The instructor's own view."""

    text: ProfileText
    slug: str
    # Waits for an admin to read what is written now.
    waiting: bool
    # Visitors see a profile (maybe an older version).
    published: bool
    photo_status: PhotoStatus
    # Short-lived link; empty unless the photo is ready.
    photo_url: str


class AdminProfileOut(MyProfileOut):
    """An admin's view, with whose it is."""

    id: UUID
    user_id: UUID
    account_name: str
    # The version the admin reads; sent back when publishing.
    version: datetime
    # What visitors see now; null when nothing.
    shown: ProfileText | None


class PublishIn(BaseModel):
    """Publish exactly the version that was read."""

    seen: datetime


class PhotoIn(BaseModel):
    """The file the browser is about to send."""

    content_type: Annotated[str, Field(max_length=100)]
    size: int = Field(ge=1)


class PhotoUploadOut(BaseModel):
    """Where to ``PUT`` the file."""

    url: str
    headers: dict[str, str]
    expires_at: datetime


class InstructorCardOut(BaseModel):
    """An instructor on a group's page. Public."""

    slug: str
    name_en: str
    name_ar: str
    headline_en: str
    headline_ar: str
    photo_url: str


class TaughtOut(BaseModel):
    """A group they teach that is on sale or running. Public."""

    slug: str
    course_title_en: str
    course_title_ar: str
    name_en: str
    name_ar: str
    starts_on: date


class InstructorOut(InstructorCardOut):
    """An instructor's page. Public."""

    bio_en: str
    bio_ar: str
    links: list[Link]
    groups: list[TaughtOut]


# --- Becoming an instructor (#476, #482) --------------------------------------------------
PersonName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=2, max_length=120, pattern=r"^[^\x00-\x1f<>]+$"
    ),
]


class ApplicationIn(BaseModel):
    """What somebody who wants to teach tells us; no account needed. Plain text."""

    full_name: PersonName
    email: Annotated[EmailStr, Field(max_length=254)]
    locale: Literal["en", "ar"]
    topic: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=3, max_length=200, pattern=r"^[^\x00-\x1f]+$"
        ),
    ]
    about: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=20, max_length=2000, pattern=r"^[^\x00]+$"
        ),
    ]
    # LinkedIn, GitHub, a video: whatever shows their work.
    link: (
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True, max_length=300, pattern=r"^https://[^\s\x00-\x1f\\@]+$"
            ),
        ]
        | None
    ) = None
    # A trap: the form hides this field, so only a bot fills it in.
    website: str = Field(default="", max_length=300)


class ApplicationReceivedOut(BaseModel):
    """The same answer for every accepted form, whoever has an account."""


class AdminApplicationOut(BaseModel):
    """An application, for admins."""

    id: UUID
    full_name: str
    email: str
    locale: str
    topic: str
    about: str
    link: str | None
    status: ApplicationStatus
    # Why it was refused; empty otherwise.
    reason: str
    created_at: datetime
    decided_at: datetime | None


class RejectIn(BaseModel):
    """The reason goes to the applicant as it is written."""

    reason: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=3, max_length=1000, pattern=r"^[^\x00]+$"
        ),
    ]


class TeachingInviteIn(BaseModel):
    """Who to invite, and the language of the email."""

    email: Annotated[EmailStr, Field(max_length=254)]
    locale: Literal["en", "ar"]


class TeachingInvitationOut(BaseModel):
    """An invitation, for admins. Never its link."""

    id: UUID
    email: str
    locale: str
    expires_at: datetime
    # Nobody opened the link in time; it can be sent again.
    expired: bool
    accepted_at: datetime | None
    # Their account, once they accepted.
    user_id: UUID | None


Token = Annotated[str, Field(min_length=20, max_length=200)]


class InvitationTokenIn(BaseModel):
    """The token of the link in the email."""

    token: Token


class OpenInvitationOut(BaseModel):
    """What the page behind the link shows its owner."""

    email: str
    full_name: str
    # They have a confirmed account: it changes, and keeps its password.
    has_account: bool
    expires_at: datetime


class AcceptInvitationIn(InvitationTokenIn):
    """Open the account. Name, password and terms only when there is no account yet."""

    full_name: PersonName | None = None
    password: str | None = Field(
        default=None, min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH
    )
    terms: TermsIn | None = None
