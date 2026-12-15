"""Request and response bodies for checkout and orders."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class CheckoutIn(BaseModel):
    """Buy a seat. Only *what* to buy; the server computes the price."""

    cohort_id: UUID
    currency: Literal["EGP", "USD"] = "EGP"
    provider: Literal["instapay"] = "instapay"
    coupon_code: str | None = Field(default=None, max_length=40)


class PaymentReferenceIn(BaseModel):
    """The student's transfer reference (from their banking app)."""

    reference: str = Field(min_length=3, max_length=120)


class PaymentOut(BaseModel):
    """How to complete payment: a redirect URL or transfer instructions."""

    redirect_url: str | None = None
    instructions: dict[str, Any] = {}


class OrderItemOut(BaseModel):
    """What was bought, for display (checkout result and order pages)."""

    # Cohort slug, used to link back to its page.
    slug: str
    name_en: str
    name_ar: str
    course_title_en: str
    course_title_ar: str


class OrderOut(BaseModel):
    """An order as its owner sees it."""

    id: UUID
    status: str
    item_type: str
    item_id: UUID
    currency: str
    subtotal_minor: int
    discount_minor: int
    amount_minor: int
    provider: str
    customer_reference: str | None
    expires_at: datetime | None
    paid_at: datetime | None
    payment: PaymentOut | None
    # None only if the cohort no longer exists.
    item: OrderItemOut | None = None


class AdminOrderOut(BaseModel):
    """An order as an admin sees it in the payments queue."""

    id: UUID
    user_id: UUID
    status: str
    item_id: UUID
    currency: str
    amount_minor: int
    provider: str
    provider_ref: str | None
    customer_reference: str | None
    created_at: datetime
    expires_at: datetime | None
    # For the admin table (#114): who paid, for what, and the short order number.
    paid_at: datetime | None = None
    order_number: str = ""
    customer_name: str | None = None
    customer_email: str | None = None
    item: OrderItemOut | None = None


class MarkPaidOut(BaseModel):
    """Result of an admin confirming a payment."""

    changed: bool
    status: str
