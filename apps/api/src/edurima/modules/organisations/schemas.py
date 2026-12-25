"""Bodies of the organisation endpoints that members use (#382)."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from edurima.modules.auth.schemas import USERNAME
from edurima.modules.organisations.models import OrgType, Role

State = Literal["draft", "upcoming", "running", "finished", "ended"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Username = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_lower=True, pattern=f"^{USERNAME.pattern}$"),
]


class MyOrganisationOut(BaseModel):
    """An organisation the caller manages or teaches in."""

    id: UUID
    name: str
    org_type: OrgType
    manager: bool


class CourseOut(BaseModel):
    """A course of an agreement."""

    id: UUID
    title_en: str
    title_ar: str
    kind: Literal["live", "recorded"]


class AgreementSummaryOut(BaseModel):
    """An agreement, for the organisation's managers. Our notes stay with us."""

    id: UUID
    title: str
    state: State
    starts_on: date
    ends_on: date
    seats: int
    # Students in its classes, and invitations that wait for an answer.
    seats_used: int
    # Teachers and managers, counted the same way (#413).
    staff_places: int
    staff_used: int
    courses: list[CourseOut]


class ClassOut(BaseModel):
    """A class in a list."""

    id: UUID
    name: str
    agreement_id: UUID
    state: State
    course_ids: list[UUID]
    teachers: list[str]
    students: int


class PersonOut(BaseModel):
    """A member. ``email`` is empty for an account the school made."""

    member_id: UUID
    role: Role
    full_name: str
    email: str
    # The login name of a child's or a school's account.
    username: str | None
    # The school made the account: it can change its password, and deletes it.
    school_account: bool
    class_ids: list[UUID]


class InvitationOut(BaseModel):
    """An invitation that waits for an answer."""

    id: UUID
    email: str
    full_name: str
    role: Role
    class_id: UUID | None
    expires_at: datetime


class OrganisationHomeOut(MyOrganisationOut):
    """The organisation's page. A teacher gets their own classes and nothing else."""

    agreements: list[AgreementSummaryOut]
    classes: list[ClassOut]
    # Managers and teachers.
    staff: list[PersonOut]
    # Students in no class: they hold no seat.
    without_class: list[PersonOut]
    invitations: list[InvitationOut]
    # The text a school confirms before it makes accounts.
    consent_version: str


class ClassGroupOut(BaseModel):
    """The private group in which we teach a live course to a class (#383)."""

    course_id: UUID
    cohort_id: UUID
    name_en: str
    name_ar: str


class ClassDetailOut(ClassOut):
    """One class with its people."""

    organisation_id: UUID
    organisation_name: str
    org_type: OrgType
    # Whether the caller can change the class, or only see it.
    manager: bool
    # One of our admins, who also chooses the groups.
    admin: bool
    courses: list[CourseOut]
    groups: list[ClassGroupOut]
    people: list[PersonOut]
    invitations: list[InvitationOut]
    consent_version: str


class MyClassCourseOut(CourseOut):
    """A course of my class. ``cohort_id``: the group with its lectures, if we teach it."""

    cohort_id: UUID | None


class MyClassOut(BaseModel):
    """A class the caller studies or teaches in, for their first page (#383)."""

    id: UUID
    name: str
    organisation_name: str
    # Before the first day the courses are listed, but closed.
    open: bool
    starts_on: date
    ends_on: date
    courses: list[MyClassCourseOut]


class GroupIn(BaseModel):
    """The group for a live course of a class, or none."""

    cohort_id: UUID | None


# --- Progress (#384) ---------------------------------------------------------------------------
class ProgressCourseOut(CourseOut):
    """A course of a class and how much there is to do in it."""

    lessons: int
    exercises: int


class CourseNumbersOut(BaseModel):
    """What one student did in one course."""

    course_id: UUID
    lessons_done: int
    exercises_done: int
    # Right answers and questions of the best try of each exercise they did.
    right: int
    asked: int
    # Only when we teach the course: lectures that took place since they joined.
    attended: int
    held: int


class ResultOut(BaseModel):
    """The best try of one student in one exercise."""

    exercise_id: UUID
    right: int
    total: int
    tries: int


class StudentProgressOut(BaseModel):
    """One student of the class. Only the class's courses: the rest is their own business."""

    member_id: UUID
    full_name: str
    # The last lesson or exercise; None if they did nothing yet.
    last_active: datetime | None
    courses: list[CourseNumbersOut]
    results: list[ResultOut]


class ExerciseProgressOut(BaseModel):
    """One exercise and how the class did in it."""

    id: UUID
    course_id: UUID
    title_en: str
    title_ar: str
    done_by: int
    # Right answers out of 100, over those who did it.
    score: int | None


class ClassSummaryOut(BaseModel):
    """A class in four numbers. Each is a percentage, or None when there is nothing to count."""

    class_id: UUID
    students: int
    # Students who did a lesson or an exercise in the last seven days.
    active: int
    lessons: int | None
    exercises: int | None
    score: int | None
    attendance: int | None


class ClassProgressOut(BaseModel):
    """Everything about how a class is doing."""

    id: UUID
    name: str
    organisation_id: UUID
    organisation_name: str
    state: State
    summary: ClassSummaryOut
    courses: list[ProgressCourseOut]
    exercises: list[ExerciseProgressOut]
    students: list[StudentProgressOut]


class ClassIn(BaseModel):
    """A class: its name and which of the agreed courses it studies."""

    name: Name
    course_ids: list[UUID] = Field(default=[], max_length=100)


class NewClassIn(ClassIn):
    """A class belongs to one agreement for good."""

    agreement_id: UUID


class InviteeIn(BaseModel):
    """Who to invite. For a young student it can be the guardian's email."""

    email: EmailStr
    full_name: Name


class InviteIn(BaseModel):
    """Invite people in one role; students always to a class."""

    role: Role
    class_id: UUID | None = None
    people: list[InviteeIn] = Field(min_length=1, max_length=100)


class SchoolConsentIn(BaseModel):
    """The school confirms the text shown on the page: the guardians agreed."""

    version: str = Field(max_length=20)
    locale: Literal["en", "ar"]


class NewAccountIn(BaseModel):
    """A student without an email."""

    full_name: Name
    birth_date: date
    # Without one we choose it.
    username: Username | None = None


class NewAccountsIn(BaseModel):
    """Accounts for a class. Larger classes send several requests."""

    consent: SchoolConsentIn
    students: list[NewAccountIn] = Field(min_length=1, max_length=50)


class CredentialsOut(BaseModel):
    """How a student logs in. We show a password once and keep only its hash."""

    member_id: UUID
    full_name: str
    username: str
    password: str


class MembersIn(BaseModel):
    """People who already belong to the organisation."""

    member_ids: list[UUID] = Field(min_length=1, max_length=200)


class MyInvitationOut(BaseModel):
    """An invitation, for the person who got it."""

    id: UUID
    organisation_name: str
    org_type: OrgType
    role: Role
    class_name: str | None
    # The student's name as the school wrote it.
    full_name: str
    # The student's age matters: ask whether it is for the caller or a child.
    ask_student: bool
    # We don't know the caller's birth date yet.
    ask_birth_date: bool


class AcceptIn(BaseModel):
    """The answer; for a student, who joins."""

    # One of the caller's children; empty for the caller.
    student_id: UUID | None = None
    # Asked when the caller joins a school as a student.
    birth_date: date | None = None
