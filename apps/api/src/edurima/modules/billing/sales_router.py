"""The admin's sales report and its file for the accountant (#436). Admin only."""

from dataclasses import asdict
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.tenancy import current_tenant
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import Principal, require_role
from edurima.modules.billing import sales

router = APIRouter(prefix="/admin", tags=["billing"])

AdminUser = Annotated[Principal, Depends(require_role("admin"))]
FirstDay = Annotated[date, Query(alias="from", description="First day, in Cairo")]
LastDay = Annotated[date, Query(alias="to", description="Last day, included")]


class MoneyOut(BaseModel):
    """Sums in one currency. ``net_minor`` can be below zero."""

    currency: str
    orders: int
    paid_minor: int
    refunded_minor: int
    net_minor: int


class SalesMonthOut(MoneyOut):
    """One month: its first day."""

    month: date


class SalesCourseOut(MoneyOut):
    """One course, all groups together, or one series. No title: it was deleted."""

    kind: Literal["course", "series"]
    title_en: str
    title_ar: str


class SalesOut(BaseModel):
    """The report; every list has one line per currency."""

    totals: list[MoneyOut]
    months: list[SalesMonthOut]
    courses: list[SalesCourseOut]


def _sums(money: sales.Money) -> dict[str, int | str]:
    """The fields every line has."""
    return {**asdict(money), "net_minor": money.net_minor}


@router.get("/sales")
async def admin_sales(
    first: FirstDay, last: LastDay, admin: AdminUser, session: ReadSession
) -> SalesOut:
    """Paid, refunded and net in a range of at most a year."""
    found = await sales.report(session, first, last)
    return SalesOut.model_validate(
        {
            "totals": [_sums(x) for x in found.totals],
            "months": [{"month": x.month, **_sums(x.money)} for x in found.months],
            "courses": [
                {
                    "kind": x.kind,
                    "title_en": x.title_en,
                    "title_ar": x.title_ar,
                    **_sums(x.money),
                }
                for x in found.courses
            ],
        }
    )


@router.get("/sales.csv", response_class=Response)
async def admin_export_sales(  # noqa: PLR0913
    first: FirstDay,
    last: LastDay,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
    locale: Literal["en", "ar"] = "en",
) -> Response:
    """Every payment and refund in the range, for Excel. The download is audited."""
    body, rows = await sales.to_csv(session, first, last, locale)
    await audit(
        session,
        request,
        admin,
        action="sales.export",
        target_type="sales",
        # The report is about the whole academy.
        target_id=current_tenant(),
        after={"from": first.isoformat(), "to": last.isoformat(), "rows": rows},
    )
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="edurima-sales-{first}-{last}.csv"',
            "Cache-Control": "no-store",
        },
    )
