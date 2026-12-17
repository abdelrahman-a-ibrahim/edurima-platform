"""Admin management of coupons (#115).

Coupons are never deleted: deactivating keeps the history of the orders that
used them. Once a coupon has been used, its code, kind, value and currency
are locked (changing them would rewrite what past buyers got); limits, dates,
target cohort and the on/off switch stay editable. ``max_uses`` can't drop
below the uses already counted.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import BadRequestError, ConflictError, NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.billing.models import Coupon

# Fields frozen once a coupon was used.
LOCKED_AFTER_USE = ("code", "kind", "value", "currency")


def _check_rules(
    kind: str, value: int, currency: str | None, starts: datetime | None, expires: datetime | None
) -> None:
    """Percent 1-100 without currency; fixed > 0 with currency; end after start."""
    if kind == "percent" and not 1 <= value <= 100:
        raise BadRequestError("Percent must be between 1 and 100.", reason="bad_percent")
    if kind == "fixed" and (value <= 0 or currency is None):
        raise BadRequestError(
            "A fixed discount needs an amount and a currency.", reason="bad_fixed"
        )
    if starts and expires and expires <= starts:
        raise BadRequestError("The end must be after the start.", reason="bad_dates")


async def list_coupons(session: AsyncSession) -> list[Coupon]:
    """All coupons, newest first."""
    rows = await session.scalars(
        select(Coupon).where(Coupon.tenant_id == current_tenant()).order_by(Coupon.id.desc())
    )
    return list(rows)


async def get_coupon(session: AsyncSession, coupon_id: UUID) -> Coupon:
    """Load one coupon of the current tenant."""
    coupon = await session.scalar(
        select(Coupon).where(Coupon.tenant_id == current_tenant(), Coupon.id == coupon_id)
    )
    if coupon is None:
        raise NotFoundError("Coupon not found.")
    return coupon


async def _ensure_code_free(session: AsyncSession, code: str, except_id: UUID | None) -> None:
    """Codes are unique per tenant (case-insensitive)."""
    other = await session.scalar(
        select(Coupon.id).where(Coupon.tenant_id == current_tenant(), Coupon.code == code)
    )
    if other is not None and other != except_id:
        raise ConflictError("This code already exists.", reason="code_taken")


async def create_coupon(session: AsyncSession, fields: dict[str, Any]) -> Coupon:
    """Create a coupon after checking its rules."""
    currency = fields.get("currency") if fields["kind"] == "fixed" else None
    _check_rules(
        fields["kind"], fields["value"], currency, fields.get("starts_at"), fields.get("expires_at")
    )
    await _ensure_code_free(session, fields["code"], None)
    coupon = Coupon(tenant_id=current_tenant(), used_count=0, **{**fields, "currency": currency})
    session.add(coupon)
    await session.flush()
    return coupon


async def update_coupon(session: AsyncSession, coupon_id: UUID, changes: dict[str, Any]) -> Coupon:
    """Edit a coupon (see the module docstring for what is locked)."""
    coupon = await get_coupon(session, coupon_id)
    if coupon.used_count > 0 and any(
        k in changes and changes[k] != getattr(coupon, k) for k in LOCKED_AFTER_USE
    ):
        raise ConflictError("This coupon was already used.", reason="coupon_in_use")
    if (
        "max_uses" in changes
        and changes["max_uses"] is not None
        and changes["max_uses"] < coupon.used_count
    ):
        raise ConflictError(
            f"It was already used {coupon.used_count} times.", reason="below_used_count"
        )
    if "code" in changes:
        await _ensure_code_free(session, changes["code"], coupon.id)
    merged = {
        **{k: getattr(coupon, k) for k in ("kind", "value", "currency", "starts_at", "expires_at")},
        **changes,
    }
    if merged["kind"] == "percent":
        merged["currency"] = None
        changes["currency"] = None
    _check_rules(
        merged["kind"],
        merged["value"],
        merged["currency"],
        merged["starts_at"],
        merged["expires_at"],
    )
    for key, value in changes.items():
        setattr(coupon, key, value)
    await session.flush()
    return coupon
