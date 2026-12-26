"""Request and response bodies for checkout and orders."""

from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator

from edurima.modules.billing.refund_policy import Rule
from edurima.modules.terms.service import TermsIn


class CheckoutIn(BaseModel):
    """Buy a seat in a group, a recorded course or a full series.

    The server computes the price.
    """

    # Exactly one of the three.
    cohort_id: UUID | None = None
    course_id: UUID | None = None
    series_id: UUID | None = None
    # With a series: the chosen group of each live course and workshop in it.
    cohort_ids: Annotated[list[UUID], Field(max_length=50)] = []
    currency: Literal["EGP", "USD"] = "EGP"
    provider: Literal["instapay", "paymob"] = "instapay"
    coupon_code: str | None = Field(default=None, max_length=40)
    # The caller's child who gets the course (#374); empty: the caller does.
    student_id: UUID | None = None
    # The price the page showed, before any coupon. Never used as the price: another
    # one now refuses the order, so nobody pays an amount they didn't see (#485).
    seen_minor: Annotated[int, Field(ge=0)] | None = None
    # They agree to the terms and the refund policy; without it there is no order (#486).
    terms: TermsIn

    @model_validator(mode="after")
    def _one_item(self) -> Self:
        """Refuse a request that names nothing, or more than one thing."""
        if sum(x is not None for x in (self.cohort_id, self.course_id, self.series_id)) != 1:
            raise ValueError("Send exactly one of cohort_id, course_id and series_id.")
        if self.cohort_ids and self.series_id is None:
            raise ValueError("cohort_ids goes with series_id only.")
        return self

    @property
    def item_type(self) -> str:
        """What kind of item this is, as orders store it."""
        if self.series_id is not None:
            return "series"
        return "course" if self.cohort_id is None else "cohort"

    @property
    def item_id(self) -> UUID:
        """The id that was sent."""
        item_id = self.cohort_id or self.course_id or self.series_id
        assert item_id is not None  # noqa: S101 (the validator checked it)
        return item_id


class SeriesQuoteOut(BaseModel):
    """What a series costs this student (before any coupon)."""

    currency: str
    price_minor: int
    # Paid before for courses of the series they already have.
    credit_minor: int
    amount_minor: int
    owned_course_ids: list[UUID]
    # They bought the series before, so they can't buy it again.
    bought: bool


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


class PayIn(BaseModel):
    """Open the hosted payment page of an order."""

    # Language of the page the student is on, so they come back to the same one.
    locale: Literal["en", "ar"]


class PaymentOut(BaseModel):
    """How to complete payment: a redirect URL or transfer instructions."""

    redirect_url: str | None = None
    instructions: dict[str, Any] = {}


class OrderItemOut(BaseModel):
    """What was bought, for display (checkout result and order pages)."""

    # Slug of the cohort, recorded course or series, used to link back to its page.
    slug: str
    # The group; empty for a recorded course and for a series.
    name_en: str
    name_ar: str
    # Title of the course, or of the series.
    course_title_en: str
    course_title_ar: str
    # The group or recorded course itself; null for a series.
    item_id: UUID | None = None
    # For ages 9 to 17: a recorded one has its page in Edurima NextGen (#403).
    young: bool = False
    # A series: the courses in this order, each with its group. Empty otherwise.
    contents: list["OrderItemOut"] = []


class MyRefundOut(BaseModel):
    """Money the payer got back, without our internal reason (#444)."""

    amount_minor: int
    created_at: datetime


class OrderOut(BaseModel):
    """An order as its owner sees it."""

    id: UUID
    status: str
    item_type: str
    item_id: UUID
    currency: str
    subtotal_minor: int
    # Paid before for courses of the series, taken off its price (#327).
    credit_minor: int
    discount_minor: int
    amount_minor: int
    provider: str
    customer_reference: str | None
    # Screenshot of the transfer: null, scanning, clean, infected or invalid.
    proof_status: str | None = None
    expires_at: datetime | None
    paid_at: datetime | None
    # Unpaid and no payment started: the student may cancel it.
    can_cancel: bool
    # Given back so far, and the groups and recorded courses closed with it (#421).
    refunded_minor: int = 0
    returned_item_ids: list[UUID] = []
    # For the receipt, oldest first (#444).
    refunds: list[MyRefundOut] = []
    payment: PaymentOut | None
    # None only if the item no longer exists.
    item: OrderItemOut | None = None
    # The child it is for; null when the payer is the student.
    student_name: str | None = None


class MyOrderOut(BaseModel):
    """One row of "My payments" (#444)."""

    id: UUID
    order_number: str
    status: str
    item_type: str
    currency: str
    amount_minor: int
    refunded_minor: int
    created_at: datetime
    expires_at: datetime | None
    paid_at: datetime | None
    # None only if the item no longer exists.
    item: OrderItemOut | None = None
    # The child it is for; null when the payer is the student.
    student_name: str | None = None


class CheckoutStudentOut(BaseModel):
    """Somebody the caller could buy this place for."""

    id: UUID
    full_name: str
    # Null when they can; else the reason of ``not_eligible``, or ``enrolled``.
    problem: str | None


class CheckoutStudentsOut(BaseModel):
    """Who this group or recorded course can be for (#374), so the page can ask."""

    # For ages 9 to 17: the page asks who the student is.
    young: bool
    # The caller themselves.
    me: CheckoutStudentOut
    # The caller's account belongs to a guardian, who can be asked to buy.
    has_guardian: bool
    children: list[CheckoutStudentOut]


class AskGuardianIn(BaseModel):
    """What the student would like: a place in a group, or a recorded course (#403)."""

    cohort_id: UUID | None = None
    course_id: UUID | None = None

    @model_validator(mode="after")
    def _one_item(self) -> "AskGuardianIn":
        """Exactly one of the two."""
        if (self.cohort_id is None) == (self.course_id is None):
            raise ValueError("send cohort_id or course_id, not both")
        return self


class RefundIn(BaseModel):
    """Money the admin already returned, and the courses to close with it (#421)."""

    # In minor units; 0 closes courses without giving money back.
    amount_minor: Annotated[int, Field(ge=0, le=100_000_000)]
    reason: Literal["window", "not_delivered", "goodwill", "other"]
    reference: Annotated[str, Field(max_length=120)] | None = None
    # Groups and recorded courses of the order that close now.
    item_ids: Annotated[list[UUID], Field(max_length=50)] = []

    @model_validator(mode="after")
    def _does_something(self) -> Self:
        """Refuse a refund that returns nothing and closes nothing."""
        if self.amount_minor == 0 and not self.item_ids:
            raise ValueError("Send an amount, courses to close, or both.")
        return self


class RefundOut(BaseModel):
    """One recorded refund."""

    amount_minor: int
    reason: str
    reference: str | None
    item_ids: list[UUID]
    created_at: datetime


class RefundResultOut(BaseModel):
    """The order after a refund."""

    # False: this refund was already recorded (a repeated click).
    changed: bool
    status: str
    refunded_minor: int


class CourseWindowOut(BaseModel):
    """What the policy says about one course of an order (#487)."""

    item_id: UUID
    rule: Rule
    until: datetime | None
    inside: bool
    percent: int | None


class RefundPolicyOut(BaseModel):
    """What the refund policy says about an order. A person decides."""

    inside: Literal["all", "some", "none"]
    amount_minor: int
    courses: list[CourseWindowOut]


class AskRefundIn(BaseModel):
    """Why the student wants their money back."""

    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=1000)]


class DeclineRefundIn(BaseModel):
    """Why the team says no; the student reads it."""

    answer: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=1000)]


class MyRefundRequestOut(BaseModel):
    """The student's last request."""

    status: Literal["open", "withdrawn", "declined", "refunded"]
    reason: str
    answer: str | None
    created_at: datetime
    answered_at: datetime | None


class OrderRefundViewOut(BaseModel):
    """Everything about giving an order back, for the order's page."""

    can_ask: bool
    # Null when there is nothing to give back.
    policy: RefundPolicyOut | None
    request: MyRefundRequestOut | None


class AdminRefundRequestOut(BaseModel):
    """An open request, as an admin sees it; the policy as it was when they asked."""

    reason: str
    created_at: datetime
    policy: RefundPolicyOut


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
    # The child it is for; null when the payer is the student.
    student_name: str | None = None
    item: OrderItemOut | None = None
    # Money given back so far, oldest first (#421).
    refunded_minor: int = 0
    refunds: list[RefundOut] = []
    # The student waits for an answer (#487).
    refund_request: AdminRefundRequestOut | None = None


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
    # Limit the coupon to one cohort, recorded course or series (None = any).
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
