"""Request and response bodies for checkout and orders."""

from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, model_validator


class CheckoutIn(BaseModel):
    """Buy a seat in a group or a recorded course. The server computes the price."""

    # Exactly one of the two.
    cohort_id: UUID | None = None
    course_id: UUID | None = None
    currency: Literal["EGP", "USD"] = "EGP"
    provider: Literal["instapay"] = "instapay"
    coupon_code: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def _one_item(self) -> Self:
        """Refuse a request that names nothing, or both."""
        if (self.cohort_id is None) == (self.course_id is None):
            raise ValueError("Send either cohort_id or course_id.")
        return self

    @property
    def item_type(self) -> str:
        """What kind of item this is, as orders store it."""
        return "course" if self.cohort_id is None else "cohort"

    @property
    def item_id(self) -> UUID:
        """The id that was sent."""
        item_id = self.cohort_id or self.course_id
        assert item_id is not None  # noqa: S101 (the validator checked it)
        return item_id


class PaymentReferenceIn(BaseModel):
    """The student's transfer reference (from their banking app)."""

    reference: str = Field(min_length=3, max_length=120)


class ProofUploadIn(BaseModel):
    """The screenshot the student is about to upload (#152)."""

    content_type: Literal["image/jpeg", "image/png", "image/webp"]
    size: int = Field(gt=0)


class ProofUploadOut(BaseModel):
    """Where to ``PUT`` the file, with exactly these headers."""

    key: str
    url: str
    headers: dict[str, str]
    expires_at: datetime


class ProofConfirmIn(BaseModel):
    """The ``key`` of a finished upload."""

    key: str = Field(min_length=10, max_length=300)


class ProofViewOut(BaseModel):
    """A short-lived link to a scanned screenshot (admins)."""

    url: str
    expires_at: datetime


class PaymentOut(BaseModel):
    """How to complete payment: a redirect URL or transfer instructions."""

    redirect_url: str | None = None
    instructions: dict[str, Any] = {}


class OrderItemOut(BaseModel):
    """What was bought, for display (checkout result and order pages)."""

    # Slug of the cohort or the recorded course, used to link back to its page.
    slug: str
    # The group; empty for a recorded course.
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
    # Screenshot of the transfer: null, scanning, clean, infected or invalid.
    proof_status: str | None = None
    expires_at: datetime | None
    paid_at: datetime | None
    payment: PaymentOut | None
    # None only if the item no longer exists.
    item: OrderItemOut | None = None


class AdminOrderOut(BaseModel):
    """An order as an admin sees it in the payments queue."""

    id: UUID
    user_id: UUID
    status: str
    item_type: str
    item_id: UUID
    currency: str
    amount_minor: int
    provider: str
    provider_ref: str | None
    customer_reference: str | None
    proof_status: str | None = None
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


# ---------------------------------------------------------------- Coupons (#115)
CouponCode = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{2,39}$")]


class AdminCouponIn(BaseModel):
    """A new coupon. ``value`` is a percent (1-100) or an amount in minor units."""

    code: CouponCode
    kind: Literal["percent", "fixed"]
    value: Annotated[int, Field(gt=0, le=100_000_000)]
    # Required for fixed discounts; ignored for percent.
    currency: Literal["EGP", "USD"] | None = None
    starts_at: AwareDatetime | None = None
    expires_at: AwareDatetime | None = None
    max_uses: Annotated[int, Field(ge=1)] | None = None
    per_user_limit: Annotated[int, Field(ge=1, le=100)] = 1
    # Limit the coupon to one cohort (None = any).
    applies_to_item_id: UUID | None = None
    is_active: bool = True


class AdminCouponPatch(BaseModel):
    """Changes to a coupon; omitted fields stay as they are."""

    code: CouponCode | None = None
    kind: Literal["percent", "fixed"] | None = None
    value: Annotated[int, Field(gt=0, le=100_000_000)] | None = None
    currency: Literal["EGP", "USD"] | None = None
    starts_at: AwareDatetime | None = None
    expires_at: AwareDatetime | None = None
    max_uses: Annotated[int, Field(ge=1)] | None = None
    per_user_limit: Annotated[int, Field(ge=1, le=100)] | None = None
    applies_to_item_id: UUID | None = None
    is_active: bool | None = None


class AdminCouponOut(BaseModel):
    """A coupon as the admin sees it."""

    id: UUID
    code: str
    kind: str
    value: int
    currency: str | None
    starts_at: datetime | None
    expires_at: datetime | None
    max_uses: int | None
    used_count: int
    per_user_limit: int
    applies_to_item_id: UUID | None
    is_active: bool
