"""What the homework endpoints take and return (#456)."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field, HttpUrl, StringConstraints, TypeAdapter

from edurima.modules.homework.models import FileStatus, WorkStatus

# todo: nothing handed in yet. missed: nothing handed in, and the last day is over.
MyStatus = Literal["todo", "missed", "handed_in", "accepted", "again"]

LongText = StringConstraints(strip_whitespace=True, max_length=5000, pattern=r"^[^\x00]*$")
_url = TypeAdapter(HttpUrl)


def _web_address(value: str) -> str:
    """Only http(s): the instructor opens it with a click."""
    _url.validate_python(value)
    return value


Link = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=500, pattern=r"^https?://[^\s\x00-\x1f]+$"),
    AfterValidator(_web_address),
]
# A file name, not a path; no control characters.
FileName = Annotated[str, Field(min_length=3, max_length=200, pattern=r"^[^/\\\x00-\x1f]+$")]


class HomeworkIn(BaseModel):
    """A homework to give, or its new text and last day."""

    # One line: it is the subject of the email.
    title: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=3, max_length=120, pattern=r"^[^\x00-\x1f]+$"
        ),
    ]
    body: Annotated[str, LongText, Field(min_length=1)]
    last_day: date


class HomeworkOut(BaseModel):
    """One homework of a group, for its staff, with how far the group is."""

    id: UUID
    title: str
    body: str
    last_day: date
    open: bool
    students: int
    handed_in: int
    # Handed in and not answered yet.
    waiting: int


class FileOut(BaseModel):
    """A file of the work; ask for its download address when it is clicked."""

    id: UUID
    name: str
    bytes: int
    status: FileStatus


class MyHomeworkOut(BaseModel):
    """One line in the student's (or guardian's) list."""

    id: UUID
    cohort_id: UUID
    title: str
    last_day: date
    status: MyStatus
    # The instructor's last words about it.
    comment: str


class MyHomeworkDetailOut(MyHomeworkOut):
    """One homework with the student's own work."""

    cohort_name_en: str
    cohort_name_ar: str
    body: str
    # They can hand in, or change what they handed in.
    open: bool
    text: str
    links: list[str]
    files: list[FileOut]
    handed_in_at: datetime | None


class WorkIn(BaseModel):
    """What the student hands in, next to the files they added."""

    text: Annotated[str, LongText] = ""
    links: list[Link] = Field(default=[], max_length=5)


class WorkOut(BaseModel):
    """What one student handed in, for the group's staff."""

    id: UUID
    name: str
    text: str
    links: list[str]
    files: list[FileOut]
    status: WorkStatus
    handed_in_at: datetime
    comment: str
    answered_at: datetime | None


class WorksOut(HomeworkOut):
    """One homework with everything handed in, what waits first."""

    cohort_id: UUID
    cohort_name_en: str
    cohort_name_ar: str
    timezone: str
    works: list[WorkOut]
    # Students of the group who handed in nothing.
    missing: list[str]


class AnswerIn(BaseModel):
    """The instructor's answer."""

    result: Literal["accepted", "again"]
    comment: Annotated[str, LongText] = ""
    # ``handed_in_at`` of the version they read.
    seen: datetime


class UploadIn(BaseModel):
    """The file someone is about to upload."""

    name: FileName
    size: int = Field(ge=1)


class UploadOut(BaseModel):
    """Where to ``PUT`` the file, and with which headers."""

    key: str
    url: str
    headers: dict[str, str]
    expires_at: datetime


class FileIn(BaseModel):
    """A finished upload."""

    name: FileName
    key: str = Field(max_length=300)


class DownloadOut(BaseModel):
    """An address that works for minutes."""

    url: str
