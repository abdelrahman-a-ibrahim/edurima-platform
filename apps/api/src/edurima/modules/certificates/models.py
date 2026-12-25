"""Certificates of completion (#425)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin


class Certificate(IdMixin, TimestampMixin, TenantMixin, Base):
    """One certificate. What it says is copied here when it is issued and never changes.

    Withdrawing keeps the row, so its check page can say so. Issuing again makes
    a new row with a new code.
    """

    __tablename__ = "certificates"
    __table_args__ = (
        UniqueConstraint("code"),
        # At most one valid certificate per student for a group, and for a recorded course.
        Index(
            "uq_certificates_group",
            "user_id",
            "cohort_id",
            unique=True,
            postgresql_where=text("withdrawn_at IS NULL AND cohort_id IS NOT NULL"),
        ),
        Index(
            "uq_certificates_course",
            "user_id",
            "course_id",
            unique=True,
            postgresql_where=text("withdrawn_at IS NULL AND cohort_id IS NULL"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # Where it was earned. A certificate outlives its course and group.
    course_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("courses.id", ondelete="SET NULL"), index=True
    )
    cohort_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("cohorts.id", ondelete="SET NULL"), index=True
    )
    # Unguessable (80 random bits), without dashes; it opens the public check page.
    code: Mapped[str] = mapped_column(String(16))
    # The name on the certificate, and the one strangers see (short for a minor).
    student_name: Mapped[str] = mapped_column(String(200))
    public_name: Mapped[str] = mapped_column(String(200))
    course_title_en: Mapped[str] = mapped_column(String(200))
    course_title_ar: Mapped[str] = mapped_column(String(200))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
