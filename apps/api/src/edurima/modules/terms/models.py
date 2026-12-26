"""The record of every time somebody agreed to our legal texts (#486)."""

from uuid import UUID

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import one_of

# Where they agreed: the sign-up form, the first sign-in with Google, the page that
# opens an instructor's account, and the checkout.
PLACES = ("signup", "google", "instructor", "checkout")


class TermsRecord(IdMixin, TimestampMixin, TenantMixin, Base):
    """One time a person agreed. Rows are only added; ``created_at`` is when."""

    __tablename__ = "terms_records"
    __table_args__ = (
        one_of("place", PLACES, "place"),
        # A repeated checkout request finds its order again: one record per order.
        UniqueConstraint("tenant_id", "order_id"),
        Index("ix_terms_records_user_id", "user_id", "id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    place: Mapped[str] = mapped_column(String(12))
    # Keys of the web app's legal pages, for example "terms" and "refunds".
    documents: Mapped[list[str]] = mapped_column(ARRAY(String(20)))
    # The date of the texts in force, and the language they were shown in.
    text_version: Mapped[str] = mapped_column(String(20))
    locale: Mapped[str] = mapped_column(String(2))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    # What they were buying, at the checkout.
    order_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL")
    )
