"""Organisations and their agreements (#381), classes and people (#382)."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import CaseInsensitiveText, one_of

ORG_TYPES = ("school", "university", "company")
# draft: nobody gets access yet. active: access from the first day to the last.
# ended: we stopped it before its last day. The dates decide the rest.
AGREEMENT_STATUSES = ("draft", "active", "ended")
# manager: the whole organisation. teacher: their own classes. student: learns.
# planning: we agree on what to do. work: being written or taught. review: the
# organisation reads or tries it. delivered: done. stopped: neither side goes on.
PROJECT_STAGES = ("planning", "work", "review", "delivered", "stopped")
MEMBER_ROLES = ("manager", "teacher", "student")
# The same lists as types: the columns hold nothing else.
OrgType = Literal["school", "university", "company"]
Role = Literal["manager", "teacher", "student"]
Stage = Literal["planning", "work", "review", "delivered", "stopped"]


class Organisation(IdMixin, TimestampMixin, TenantMixin, Base):
    """A customer that brings its own students or staff.

    Not a tenant: it lives inside our platform, next to our other students.
    """

    __tablename__ = "organisations"
    __table_args__ = (one_of("org_type", ORG_TYPES, "org_type"),)

    name: Mapped[str] = mapped_column(String(160))
    org_type: Mapped[OrgType] = mapped_column(String(12))
    # Who we talk to. They get no access from this: members are another matter (#382).
    contact_name: Mapped[str] = mapped_column(String(120), default="")
    contact_email: Mapped[str | None] = mapped_column(CaseInsensitiveText)
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    # For us only.
    notes: Mapped[str] = mapped_column(Text, default="")
    # Kept for the history, out of the list.
    archived: Mapped[bool] = mapped_column(default=False)


class Agreement(IdMixin, TimestampMixin, TenantMixin, Base):
    """Which courses, for how many students, from when to when."""

    __tablename__ = "agreements"
    __table_args__ = (
        one_of("status", AGREEMENT_STATUSES, "status"),
        CheckConstraint("seats > 0", name="seats_positive"),
        CheckConstraint("staff_places > 0", name="staff_places_positive"),
        CheckConstraint("ends_on >= starts_on", name="dates_in_order"),
    )

    organisation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("organisations.id", ondelete="RESTRICT"), index=True
    )
    # E.g. "Grades 7 to 9, 2026/27".
    title: Mapped[str] = mapped_column(String(160))
    seats: Mapped[int]
    # Teachers and managers, who open the courses without a seat (#413).
    staff_places: Mapped[int] = mapped_column(default=20, server_default=text("20"))
    # Both days count, in Cairo.
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(8), default="draft")
    # Price, payment dates and anything else we agreed. For us only.
    notes: Mapped[str] = mapped_column(Text, default="")


class AgreementCourse(IdMixin, TimestampMixin, TenantMixin, Base):
    """One course of an agreement."""

    __tablename__ = "agreement_courses"
    __table_args__ = (UniqueConstraint("agreement_id", "course_id"),)

    agreement_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("agreements.id", ondelete="CASCADE")
    )
    course_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("courses.id", ondelete="RESTRICT"), index=True
    )


class OrganisationClass(IdMixin, TimestampMixin, TenantMixin, Base):
    """A class of an organisation. Its agreement says when it is open and counts its seats."""

    __tablename__ = "organisation_classes"

    organisation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("organisations.id", ondelete="RESTRICT"), index=True
    )
    agreement_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("agreements.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))


class ClassCourse(IdMixin, TimestampMixin, TenantMixin, Base):
    """A course this class studies. It goes when the agreement loses the course."""

    __tablename__ = "organisation_class_courses"
    __table_args__ = (UniqueConstraint("class_id", "agreement_course_id"),)

    class_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("organisation_classes.id", ondelete="CASCADE")
    )
    agreement_course_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("agreement_courses.id", ondelete="CASCADE"), index=True
    )
    # The private group in which we teach this live course to the class (#383). Empty:
    # a recorded course, or the school's own teacher gives the lessons.
    cohort_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cohorts.id", ondelete="RESTRICT"), index=True
    )


class OrganisationMember(IdMixin, TimestampMixin, TenantMixin, Base):
    """A person of an organisation, in one role. Someone can have two roles."""

    __tablename__ = "organisation_members"
    __table_args__ = (
        UniqueConstraint("organisation_id", "user_id", "role"),
        one_of("role", MEMBER_ROLES, "role"),
        # Who agreed, to which text, or nothing at all.
        CheckConstraint(
            "(consent_version IS NULL) = (consent_by IS NULL)", name="consent_complete"
        ),
    )

    organisation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("organisations.id", ondelete="RESTRICT")
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[Role] = mapped_column(String(8))
    # Only for an account the school made: who confirmed that the guardians agreed,
    # to which text, and from where. ``created_at`` says when.
    consent_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    consent_version: Mapped[str | None] = mapped_column(String(20))
    consent_locale: Mapped[str | None] = mapped_column(String(2))
    consent_ip: Mapped[str | None] = mapped_column(String(64))


class ClassMember(IdMixin, TimestampMixin, TenantMixin, Base):
    """A teacher or a student in a class; the role is the member's."""

    __tablename__ = "organisation_class_members"
    __table_args__ = (UniqueConstraint("class_id", "member_id"),)

    class_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("organisation_classes.id", ondelete="CASCADE")
    )
    member_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("organisation_members.id", ondelete="CASCADE"), index=True
    )


class OrganisationInvitation(IdMixin, TimestampMixin, TenantMixin, Base):
    """An email that may join. The row goes when they answer, or when it expires.

    There is no secret link: only a person who proved that the address is theirs
    can answer. A pending invitation of a student holds a seat.
    """

    __tablename__ = "organisation_invitations"
    __table_args__ = (
        # The same guardian can be invited for two children, so the name counts too.
        UniqueConstraint(
            "organisation_id",
            "email",
            "role",
            "class_id",
            "full_name",
            name="uq_organisation_invitations_person",
            postgresql_nulls_not_distinct=True,
        ),
        one_of("role", MEMBER_ROLES, "role"),
        CheckConstraint("role <> 'student' OR class_id IS NOT NULL", name="student_has_class"),
    )

    organisation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("organisations.id", ondelete="CASCADE")
    )
    class_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("organisation_classes.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(CaseInsensitiveText, index=True)
    role: Mapped[Role] = mapped_column(String(8))
    # As the school wrote it: the student's name, also when a guardian is invited.
    full_name: Mapped[str] = mapped_column(String(120))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Project(IdMixin, TimestampMixin, TenantMixin, Base):
    """Work we do for an organisation, such as writing a curriculum (#385). For us only."""

    __tablename__ = "organisation_projects"
    __table_args__ = (
        one_of("stage", PROJECT_STAGES, "stage"),
        CheckConstraint("due_on >= starts_on", name="dates_in_order"),
    )

    organisation_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("organisations.id", ondelete="RESTRICT"), index=True
    )
    title: Mapped[str] = mapped_column(String(160))
    stage: Mapped[Stage] = mapped_column(String(12), default="planning")
    # Empty until we know them.
    starts_on: Mapped[date | None] = mapped_column(Date)
    due_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str] = mapped_column(Text, default="")


class ProjectFile(IdMixin, TimestampMixin, TenantMixin, Base):
    """A file of a project: a plan, a draft unit, notes from the school (#385)."""

    __tablename__ = "organisation_project_files"

    project_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("organisation_projects.id", ondelete="CASCADE"),
        index=True,
    )
    # Shown to the admin and used as the name of the download.
    name: Mapped[str] = mapped_column(String(200))
    key: Mapped[str] = mapped_column(String(300))
    bytes: Mapped[int] = mapped_column(BigInteger)
