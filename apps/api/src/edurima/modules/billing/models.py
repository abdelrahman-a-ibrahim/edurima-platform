"""Orders and coupons.

An order is one purchase attempt. Its status only moves through the state
machine in ``billing.service`` (#97). Amounts are integers in minor units and
are always computed by the server, never taken from the client.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import CaseInsensitiveText, one_of

ORDER_STATUSES = ("pending", "paid", "failed", "expired", "refunded")
PAYMENT_PROVIDERS = ("instapay", "paymob", "paddle", "manual")
# "series" is several courses in one order (#326); the order's contents are in OrderItem.
ITEM_TYPES = ("cohort", "course", "series")
LINE_TYPES = ("cohort", "course")
CURRENCIES = ("EGP", "USD")

# Why money went back (#421): inside the policy's window, a course or lectures we
# didn't deliver, our own choice, or something else.
REFUND_REASONS = ("window", "not_delivered", "goodwill", "other")
# "refunded": an admin recorded a refund while the request was open.
REFUND_REQUEST_STATUSES = ("open", "withdrawn", "declined", "refunded")

# What the antivirus job said about the payment screenshot (#152).
PROOF_STATUSES = ("scanning", "clean", "infected", "invalid")


class Order(IdMixin, TimestampMixin, TenantMixin, Base):
    """A purchase attempt for one cohort seat, one course or a full series.

    ``user_id`` pays and owns the order; ``learner_id`` gets the course.
    """

    __tablename__ = "orders"
    __table_args__ = (
        one_of("status", ORDER_STATUSES, "status"),
        one_of("provider", PAYMENT_PROVIDERS, "provider"),
        one_of("item_type", ITEM_TYPES, "item_type"),
        one_of("currency", CURRENCIES, "currency"),
        CheckConstraint(
            "subtotal_minor >= 0 AND credit_minor >= 0 AND discount_minor >= 0 "
            "AND amount_minor >= 0 "
            "AND amount_minor = subtotal_minor - credit_minor - discount_minor",
            name="amounts_consistent",
        ),
        # Never give back more than was paid, whatever the code does.
        CheckConstraint("refunded_minor BETWEEN 0 AND amount_minor", name="refunded_within_amount"),
        # A provider's payment reference maps to exactly one order (dedupes webhooks).
        Index(
            "uq_orders_provider_ref",
            "provider",
            "provider_ref",
            unique=True,
            postgresql_where=text("provider_ref IS NOT NULL"),
        ),
        one_of("proof_status", PROOF_STATUSES, "proof_status"),
        # Retried checkout requests with the same key return the same order.
        UniqueConstraint("tenant_id", "user_id", "idempotency_key"),
        Index("ix_orders_status_expires_at", "status", "expires_at"),
        # The sales report asks by the day of the payment (#436).
        Index(
            "ix_orders_paid_at",
            "tenant_id",
            "paid_at",
            postgresql_where=text("paid_at IS NOT NULL"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # The guardian's child who gets the course (#374). Empty: the payer is the student.
    student_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    item_type: Mapped[str] = mapped_column(String(16))
    # Cohort, course or series id, depending on item_type.
    item_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), index=True)
    currency: Mapped[str] = mapped_column(String(3))
    subtotal_minor: Mapped[int] = mapped_column(Integer)
    # Paid before for courses of this series (#327); taken off before the coupon.
    credit_minor: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # What the coupon took off.
    discount_minor: Mapped[int] = mapped_column(Integer, default=0)
    amount_minor: Mapped[int] = mapped_column(Integer)
    coupon_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("coupons.id", ondelete="RESTRICT")
    )
    status: Mapped[str] = mapped_column(String(16), default="pending")
    provider: Mapped[str] = mapped_column(String(16))
    # The provider's transaction/intention reference (Paymob id, InstaPay reference ...).
    provider_ref: Mapped[str | None] = mapped_column(String(120))
    # The provider's page where the student pays (Paymob, #101). Opening it needs no login.
    checkout_url: Mapped[str | None] = mapped_column(Text)
    # The provider's id of the payment that arrived for this order (#102), also when
    # the order could not be completed and a person has to decide.
    provider_payment_id: Mapped[str | None] = mapped_column(String(120))
    idempotency_key: Mapped[str] = mapped_column(String(80))
    # What the student told us about their payment (e.g. InstaPay transfer reference).
    customer_reference: Mapped[str | None] = mapped_column(String(120))
    # Screenshot of the transfer (#152): its storage key, the scan's verdict and
    # the ETag of the version that was scanned. Bad files lose their key.
    proof_key: Mapped[str | None] = mapped_column(String(300))
    proof_status: Mapped[str | None] = mapped_column(String(16))
    proof_etag: Mapped[str | None] = mapped_column(String(100))
    proof_uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When we last asked the provider about this unpaid order (#103).
    provider_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Seat hold expiry for pending orders (e.g. 15 minutes after checkout).
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the payer was told that the hold is about to end (#445).
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Money given back so far (#421): the sum of the order's ``OrderRefund`` rows.
    refunded_minor: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    @property
    def learner_id(self) -> UUID:
        """Who gets the course: ``user_id`` is who pays, and owns the order."""
        return self.student_id or self.user_id


class OrderItem(IdMixin, TimestampMixin, TenantMixin, Base):
    """One course of a series order: a seat in the chosen group, or a recorded course.

    Written once at checkout, so changing the series later never changes what
    earlier buyers got. Orders of a single item have no rows here.
    """

    __tablename__ = "order_items"
    __table_args__ = (
        one_of("item_type", LINE_TYPES, "item_type"),
        UniqueConstraint("order_id", "item_id"),
    )

    order_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(Integer)
    item_type: Mapped[str] = mapped_column(String(16))
    item_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), index=True)


class OrderRefund(IdMixin, TimestampMixin, TenantMixin, Base):
    """Money given back for an order, courses closed with it, or both (#421).

    Written once and never changed: together with the order it is the purchase
    record that tax law makes us keep. Who recorded it is in the audit log.
    """

    __tablename__ = "order_refunds"
    __table_args__ = (
        one_of("reason", REFUND_REASONS, "reason"),
        CheckConstraint("amount_minor >= 0", name="amount_non_negative"),
        # A repeated click sends the same key and finds the first refund.
        UniqueConstraint("order_id", "idempotency_key"),
        # The sales report asks by the day of the refund (#436).
        Index("ix_order_refunds_created_at", "tenant_id", "created_at"),
    )

    order_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE")
    )
    amount_minor: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(16))
    # The bank's or provider's reference of the transfer back, if there is one.
    reference: Mapped[str | None] = mapped_column(String(120))
    # The groups and recorded courses of the order that closed with this refund.
    item_ids: Mapped[list[UUID]] = mapped_column(ARRAY(PG_UUID(as_uuid=True)), default=list)
    idempotency_key: Mapped[str] = mapped_column(String(80))


class RefundRequest(IdMixin, TimestampMixin, TenantMixin, Base):
    """A student asks for the money of an order back (#487). A person answers."""

    __tablename__ = "refund_requests"
    __table_args__ = (
        one_of("status", REFUND_REQUEST_STATUSES, "status"),
        # One open request per order; older ones stay as history.
        Index(
            "uq_refund_requests_open_order",
            "order_id",
            unique=True,
            postgresql_where=text("status = 'open'"),
        ),
        Index("ix_refund_requests_order_id", "order_id"),
    )

    order_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE")
    )
    status: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str] = mapped_column(Text)
    # What the policy said when they asked (``refund_policy.Verdict``).
    policy: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # Why the team said no.
    answer: Mapped[str | None] = mapped_column(Text)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TransferSettings(IdMixin, TimestampMixin, TenantMixin, Base):
    """Where and how students pay by InstaPay (#484). One row per academy."""

    __tablename__ = "transfer_settings"
    __table_args__ = (
        UniqueConstraint("tenant_id"),
        CheckConstraint("hold_hours BETWEEN 2 AND 168", name="hold_hours"),
        CheckConstraint("reminder_hours BETWEEN 0 AND hold_hours / 2", name="reminder_hours"),
    )

    address: Mapped[str] = mapped_column(String(100))
    holder: Mapped[str] = mapped_column(String(120))
    hold_hours: Mapped[int] = mapped_column(Integer)
    reminder_hours: Mapped[int] = mapped_column(Integer)


class Coupon(IdMixin, TimestampMixin, TenantMixin, Base):
    """A discount code, e.g. an early-bird pre-sale code."""

    __tablename__ = "coupons"
    __table_args__ = (
        UniqueConstraint("tenant_id", "code"),
        one_of("kind", ("percent", "fixed"), "kind"),
        CheckConstraint(
            "(kind = 'percent' AND value BETWEEN 1 AND 100) OR "
            "(kind = 'fixed' AND value > 0 AND currency IS NOT NULL)",
            name="value_valid",
        ),
        CheckConstraint("used_count >= 0", name="used_count_non_negative"),
        CheckConstraint("max_uses IS NULL OR used_count <= max_uses", name="within_max_uses"),
    )

    code: Mapped[str] = mapped_column(CaseInsensitiveText)
    kind: Mapped[str] = mapped_column(String(8))
    # Percent (1-100) or a fixed amount in minor units of ``currency``.
    value: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str | None] = mapped_column(String(3))
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    max_uses: Mapped[int | None] = mapped_column(Integer)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    per_user_limit: Mapped[int] = mapped_column(Integer, default=1)
    # Restrict the coupon to one cohort/course; None = valid for everything.
    applies_to_item_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    is_active: Mapped[bool] = mapped_column(default=True)
