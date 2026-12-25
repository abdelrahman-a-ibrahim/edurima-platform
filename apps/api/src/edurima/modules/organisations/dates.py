"""When an agreement is open (#381): in Python (``state_of``) and in SQL (``running``).

Nothing has to run at midnight to open or close an agreement: whoever asks
compares its two dates with today.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, and_

from edurima.core.tenancy import current_tenant
from edurima.modules.organisations.models import Agreement
from edurima.modules.organisations.schemas import State

CAIRO = ZoneInfo("Africa/Cairo")


def today() -> date:
    """The date in Cairo, which the agreements are written in."""
    return datetime.now(CAIRO).date()


def state_of(agreement: Agreement, day: date | None = None) -> State:
    """What an agreement is today: its status and its dates together."""
    day = day or today()
    if agreement.status == "draft":
        return "draft"
    if agreement.status == "ended":
        return "ended"
    if day < agreement.starts_on:
        return "upcoming"
    return "running" if day <= agreement.ends_on else "finished"


def running() -> ColumnElement[bool]:
    """The same rule as a condition on ``Agreement``, for queries that give access."""
    day = today()
    return and_(
        Agreement.tenant_id == current_tenant(),
        Agreement.status == "active",
        Agreement.starts_on <= day,
        Agreement.ends_on >= day,
    )
