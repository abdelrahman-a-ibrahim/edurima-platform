"""What a place in a group costs now (#485).

One rule for the catalogue and the checkout, so a page never shows another price
than the one that is charged: the group's own price wins over the course's, and
an early price wins over both until its last moment.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from edurima.modules.catalog.service import CourseInfo
from edurima.modules.cohorts.models import Cohort
from edurima.modules.cohorts.service import CohortInfo


@dataclass(frozen=True)
class GroupPrice:
    """The price now, in minor units, and the normal one."""

    egp_minor: int
    usd_minor: int
    regular_egp_minor: int
    regular_usd_minor: int
    # The last moment of the early price; None while the normal price counts.
    early_until: datetime | None = None


def price_now(
    cohort: CohortInfo | Cohort, course: CourseInfo, now: datetime | None = None
) -> GroupPrice:
    """The price of ``cohort`` at this moment.

    An early price that is no longer lower (the normal price was changed after it)
    is ignored: a student never pays more for being early. Without an early price
    in dollars, dollars stay as they are.
    """
    own_egp, own_usd = cohort.price_egp_minor, cohort.price_usd_minor
    egp = course.price_egp_minor if own_egp is None else own_egp
    usd = course.price_usd_minor if own_usd is None else own_usd
    until, early = cohort.early_until, cohort.early_price_egp_minor
    if until is None or early is None or until <= (now or datetime.now(UTC)) or early >= egp:
        return GroupPrice(egp, usd, egp, usd)
    early_usd = cohort.early_price_usd_minor
    return GroupPrice(early, usd if early_usd is None else min(early_usd, usd), egp, usd, until)
