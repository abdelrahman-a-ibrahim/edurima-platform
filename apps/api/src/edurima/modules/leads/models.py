"""A request from the pages for organisations (#32, #380), or a question from the help page (#446).

Anyone can send one, logged in or not, so there is no link to a user: the
person is known by the email they typed.
"""

from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import CaseInsensitiveText, one_of

KINDS = (
    # For companies: a talk about one problem, a review of an existing setup, a private course.
    "consultation",
    "infra_review",
    "team_training",
    # For schools and universities (#380): our courses in their curriculum, writing a
    # curriculum with them, and training their teachers.
    "platform_access",
    "curriculum",
    "teacher_training",
    # From the help page (#446): anybody, about anything.
    "question",
)
ORG_TYPES = ("school", "university", "company")
# new: nobody answered yet. contacted: we replied. closed: nothing left to do.
STATUSES = ("new", "contacted", "closed")


class Lead(IdMixin, TimestampMixin, TenantMixin, Base):
    """One request, and how far the team got with it."""

    __tablename__ = "leads"
    __table_args__ = (
        one_of("kind", KINDS, "kind"),
        one_of("status", STATUSES, "status"),
        one_of("org_type", ORG_TYPES, "org_type"),
        one_of("locale", ("en", "ar"), "locale"),
        # The admin list: one status, newest first (UUIDv7 ids are in time order).
        Index("ix_leads_tenant_id_status", "tenant_id", "status", "id"),
    )

    kind: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(16), default="new", server_default="new")
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(CaseInsensitiveText)
    # Name of the company, school or university.
    company: Mapped[str | None] = mapped_column(String(120))
    # Which page the request came from; null for requests older than #380.
    org_type: Mapped[str | None] = mapped_column(String(12))
    phone: Mapped[str | None] = mapped_column(String(32))
    # How many people would attend a private training.
    team_size: Mapped[int | None]
    # Schools and universities: how many students, and which grades or years.
    students: Mapped[int | None]
    grades: Mapped[str | None] = mapped_column(String(120))
    message: Mapped[str] = mapped_column(Text)
    # Language of the page they used: answer them in it.
    locale: Mapped[str] = mapped_column(String(2))
