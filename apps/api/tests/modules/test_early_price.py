"""A lower price for a group until a moment (#485)."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from edurima.core.config import Settings
from edurima.main import create_app
from edurima.modules.admin.models import AuditEntry
from edurima.modules.catalog.models import Course
from edurima.modules.cohorts import router as catalog_router
from edurima.modules.cohorts.models import Cohort
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _buy, _db, app_settings, student
from tests.modules.test_catalog_and_seats import _make_cohort

__all__ = ["app_settings", "student"]
pytestmark = requires_db

# The course of ``_make_cohort`` costs 5000 pounds or 150 dollars.
NORMAL = {"egp_minor": 500000, "usd_minor": 15000}


@pytest.fixture
def admin(app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    with TestClient(create_app(app_settings), headers=_admin_headers(app_settings)) as client:
        yield client


def _in(**time: float) -> str:
    """A moment from now."""
    return (datetime.now(UTC) + timedelta(**time)).isoformat()


def _set(admin: TestClient, cohort_id: UUID, **body: Any) -> Any:
    """Set the early price: 4000 pounds for ten days, unless told otherwise."""
    body = {"price_egp_minor": 400000, "until": _in(days=10), **body}
    return admin.put(f"/admin/cohorts/{cohort_id}/early-price", json=body)


def _change(cohort_id: UUID, **values: Any) -> None:
    """Change the group's row directly, for example to let time pass."""
    _db(lambda s: s.execute(update(Cohort).where(Cohort.id == cohort_id).values(**values)))


def test_page_and_checkout_agree_until_the_last_moment(
    admin: TestClient,
    student: TestClient,  # noqa: F811
) -> None:
    slug, cohort_id = asyncio.run(_make_cohort())
    page = admin.get(f"/catalog/cohorts/{slug}").json()
    assert (page["price"], page["early"]) == (NORMAL, None)

    # Set: the page changes at once, and checkout asks for the same amount.
    saved = _set(admin, cohort_id)
    assert saved.status_code == 200 and saved.json()["early"]["active"] is True
    page = admin.get(f"/catalog/cohorts/{slug}").json()
    # Without an early price in dollars, dollars stay.
    assert page["price"] == {"egp_minor": 400000, "usd_minor": 15000}
    assert page["early"]["regular"] == NORMAL
    order = _buy(student, cohort_id, seen_minor=400000).json()
    assert (order["status"], order["amount_minor"]) == ("pending", 400000)

    # Over: the normal price is back by itself; the order that was made keeps its price.
    _change(cohort_id, early_until=datetime.now(UTC) - timedelta(seconds=1))
    detail = admin.get(f"/admin/cohorts/{cohort_id}").json()
    assert detail["early"]["active"] is False
    assert student.get(f"/orders/{order['id']}").json()["amount_minor"] == 400000


def test_nobody_pays_a_price_they_did_not_see(student: TestClient) -> None:  # noqa: F811
    _, cohort_id = asyncio.run(_make_cohort(seats=1))
    _change(
        cohort_id,
        early_price_egp_minor=400000,
        early_until=datetime.now(UTC) - timedelta(seconds=1),
    )
    # The page was open while the early price ended.
    refused = _buy(student, cohort_id, seen_minor=400000)
    assert (refused.status_code, refused.json()["code"]) == (409, "price_changed")
    # Nothing was held, and what the page says is never the price.
    assert _db(lambda s: s.scalar(select(Cohort.seats_taken).where(Cohort.id == cohort_id))) == 0
    assert _buy(student, cohort_id, seen_minor=1).status_code == 409
    assert _buy(student, cohort_id, seen_minor=500000).json()["amount_minor"] == 500000


async def test_a_page_is_never_cached_past_the_end() -> None:
    kept: list[int] = []

    class Store:
        async def set(self, _key: str, _value: str, ttl: int) -> None:
            kept.append(ttl)

    class Early:
        def __init__(self, seconds: float) -> None:
            self.until = datetime.now(UTC) + timedelta(seconds=seconds)

    class Group:
        def __init__(self, seconds: float | None) -> None:
            self.early = None if seconds is None else Early(seconds)

    class Request:
        class app:  # noqa: N801 (the shape of a request)
            class state:  # noqa: N801
                store = Store()

    for groups in ([None], [None, 3600], [3600, 10.5], [0.5]):
        await catalog_router._cache(Request(), "k", {}, [Group(x) for x in groups])  # type: ignore[arg-type,misc]
    # A page that changes within a second isn't kept at all.
    assert kept == [30, 30, 10]


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ({"price_egp_minor": 500000}, "early_not_lower"),
        ({"price_usd_minor": 15000}, "early_not_lower"),
        ({"until": "2026-01-01T00:00:00Z"}, "past_date"),
        ({"price_egp_minor": 0}, None),
        # Without an offset nobody knows which moment it is.
        ({"until": "2027-01-10T20:00:00"}, None),
    ],
)
def test_a_wrong_early_price_is_refused(
    admin: TestClient, body: dict[str, Any], reason: str | None
) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    r = _set(admin, cohort_id, **body)
    assert r.status_code == (400 if reason else 422)
    assert reason is None or r.json()["reason"] == reason
    assert admin.get(f"/admin/cohorts/{cohort_id}").json()["early"] is None


@pytest.mark.parametrize("status", ["running", "private", "completed", "cancelled"])
def test_only_a_group_that_is_or_will_be_on_sale(admin: TestClient, status: str) -> None:
    _, cohort_id = asyncio.run(_make_cohort(cohort_status=status))
    r = _set(admin, cohort_id)
    assert (r.status_code, r.json()["reason"]) == (409, "not_for_sale")


def test_ending_it_early_is_audited_once(admin: TestClient) -> None:
    slug, cohort_id = asyncio.run(_make_cohort())
    _set(admin, cohort_id, price_usd_minor=12000)
    path = f"/admin/cohorts/{cohort_id}/early-price"
    for _ in range(2):
        assert admin.delete(path).json()["early"] is None
    assert admin.get(f"/catalog/cohorts/{slug}").json()["price"] == NORMAL

    async def read(session: Any) -> list[Any]:
        rows = await session.scalars(
            select(AuditEntry)
            .where(AuditEntry.target_id == cohort_id, AuditEntry.action == "cohort.early_price")
            .order_by(AuditEntry.id)
        )
        return [(r.before["early_price_egp_minor"], r.after["early_price_egp_minor"]) for r in rows]

    assert _db(read) == [(None, 400000), (400000, None)]


def test_students_cannot_change_it(student: TestClient) -> None:  # noqa: F811
    _, cohort_id = asyncio.run(_make_cohort())
    assert _set(student, cohort_id).status_code == 403
    assert student.delete(f"/admin/cohorts/{cohort_id}/early-price").status_code == 403


def test_a_normal_price_below_it_wins(admin: TestClient, student: TestClient) -> None:  # noqa: F811
    slug, cohort_id = asyncio.run(_make_cohort())
    _set(admin, cohort_id)
    # Somebody lowers the course's price later: being early never costs more.
    _db(
        lambda s: s.execute(
            update(Course).where(Course.slug == f"course-{slug}").values(price_egp_minor=300000)
        )
    )
    assert _buy(student, cohort_id).json()["amount_minor"] == 300000
    assert admin.get(f"/admin/cohorts/{cohort_id}").json()["early"]["active"] is False


def test_a_copy_starts_with_the_normal_price(admin: TestClient) -> None:
    slug, cohort_id = asyncio.run(_make_cohort())
    _set(admin, cohort_id)
    body = {
        "slug": f"{slug}-2",
        "name_en": "Again",
        "name_ar": "مرة أخرى",
        "starts_on": (datetime.now(UTC) + timedelta(days=90)).date().isoformat(),
    }
    copy = admin.post(f"/admin/cohorts/{cohort_id}/copy", json=body).json()
    assert copy["early"] is None


def test_the_database_wants_an_end_for_it() -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    with pytest.raises(IntegrityError):
        _change(cohort_id, early_price_egp_minor=400000)
