"""Public cohort catalog (#92) and atomic seat accounting (#127)."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.tenancy import reset_current_tenant, set_current_tenant
from edurima.main import create_app
from edurima.modules.catalog.models import Course
from edurima.modules.cohorts import service
from edurima.modules.cohorts.models import Cohort, CohortSession
from tests.conftest import TEST_DATABASE_URL, requires_db
from tests.modules.test_auth import _ensure_default_tenant

pytestmark = requires_db

# Realistic names: a local worker may email test data to Mailpit, where people review it.
LECTURES = ("Why Kubernetes", "Kubernetes architecture")


async def _make_cohort(
    *,
    course_status: str = "published",
    cohort_status: str = "open",
    seats: int = 3,
    price_override: int | None = None,
    first_lecture_at: datetime | None = None,
) -> tuple[str, UUID]:
    """Create a course + cohort (+2 weekly sessions) in the default tenant and commit."""
    engine = create_async_engine(TEST_DATABASE_URL)
    slug = f"k8s-{uuid4().hex[:8]}"
    async with async_sessionmaker(engine)() as s, s.begin():
        course = Course(
            tenant_id=DEFAULT_TENANT_ID,
            slug=f"course-{slug}",
            status=course_status,
            title_en="Kubernetes",
            title_ar="Kubernetes",
            price_egp_minor=500000,
            price_usd_minor=15000,
            description_en="Deep dive",
            description_ar="تعمق",
        )
        s.add(course)
        await s.flush()
        cohort = Cohort(
            tenant_id=DEFAULT_TENANT_ID,
            course_id=course.id,
            slug=slug,
            name_en="Kubernetes, 24 January 2027 group",
            name_ar="Kubernetes، مجموعة 24 يناير 2027",
            status=cohort_status,
            starts_on=date(2027, 1, 24),
            seat_limit=seats,
            price_egp_minor=price_override,
        )
        s.add(cohort)
        await s.flush()
        for i in (1, 2):
            s.add(
                CohortSession(
                    tenant_id=DEFAULT_TENANT_ID,
                    cohort_id=cohort.id,
                    position=i,
                    title_en=LECTURES[i - 1],
                    title_ar=LECTURES[i - 1],
                    starts_at=(first_lecture_at or datetime(2027, 1, 24, 18, tzinfo=UTC))
                    + timedelta(weeks=i - 1),
                    # Capitals on purpose: attendance must match XMPP's lower case (#302).
                    room_name=f"Room-{uuid4().hex}",
                )
            )
        cohort_id = cohort.id
    await engine.dispose()
    return slug, cohort_id


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    asyncio.run(_ensure_default_tenant())
    with TestClient(create_app(settings.model_copy(update={"redis_url": None}))) as c:
        yield c


def test_cohort_page_shows_schedule_and_effective_price(client: TestClient) -> None:
    slug, _ = asyncio.run(_make_cohort(price_override=400000))
    body = client.get(f"/catalog/cohorts/{slug}").json()
    # The cohort's price override wins over the course price; USD falls back to the course.
    assert body["price"] == {"egp_minor": 400000, "usd_minor": 15000}
    assert body["seats_left"] == 3
    assert [s["position"] for s in body["sessions"]] == [1, 2]
    # Private fields never appear publicly.
    assert "room_name" not in str(body)


def test_unpublished_or_draft_cohorts_are_hidden(client: TestClient) -> None:
    draft_course, _ = asyncio.run(_make_cohort(course_status="draft"))
    draft_cohort, _ = asyncio.run(_make_cohort(cohort_status="draft"))
    assert client.get(f"/catalog/cohorts/{draft_course}").status_code == 404
    assert client.get(f"/catalog/cohorts/{draft_cohort}").status_code == 404
    listed = {c["slug"] for c in client.get("/catalog/cohorts?limit=50").json()["items"]}
    assert draft_course not in listed and draft_cohort not in listed


def test_listing_paginates(client: TestClient) -> None:
    for _ in range(3):
        asyncio.run(_make_cohort())
    first = client.get("/catalog/cohorts?limit=2").json()
    assert len(first["items"]) <= 2 and first["next_cursor"]
    second = client.get(f"/catalog/cohorts?limit=2&cursor={first['next_cursor']}").json()
    assert {c["slug"] for c in first["items"]}.isdisjoint({c["slug"] for c in second["items"]})


async def _reserve(cohort_id: UUID) -> Any:
    """Try to take one seat in its own transaction; return seats left or the error."""
    engine = create_async_engine(TEST_DATABASE_URL)
    token = set_current_tenant(DEFAULT_TENANT_ID)
    try:
        async with async_sessionmaker(engine)() as s, s.begin():
            return await service.reserve_seat(s, cohort_id)
    except (service.SoldOutError, service.BookingClosedError) as exc:
        return exc
    finally:
        reset_current_tenant(token)
        await engine.dispose()


def test_seats_run_out_and_cohort_becomes_full() -> None:
    asyncio.run(_ensure_default_tenant())
    _, cohort_id = asyncio.run(_make_cohort(seats=2))
    assert asyncio.run(_reserve(cohort_id)) == 1
    assert asyncio.run(_reserve(cohort_id)) == 0
    assert isinstance(asyncio.run(_reserve(cohort_id)), service.SoldOutError)


def test_booking_closes_one_hour_before_the_first_lecture(client: TestClient) -> None:
    now = datetime.now(UTC)
    # 61 minutes before the first lecture a seat can still be booked...
    slug, still_open = asyncio.run(_make_cohort(first_lecture_at=now + timedelta(minutes=61)))
    assert isinstance(asyncio.run(_reserve(still_open)), int)
    # ...and the catalog tells the website when booking closes.
    closes_at = client.get(f"/catalog/cohorts/{slug}").json()["booking_closes_at"]
    assert abs(datetime.fromisoformat(closes_at) - (now + timedelta(minutes=1))) < timedelta(
        seconds=1
    )

    # 59 minutes before, or after the first lecture, booking is closed (seats are left).
    for start in (now + timedelta(minutes=59), now - timedelta(days=2)):
        _, closed = asyncio.run(_make_cohort(first_lecture_at=start))
        assert isinstance(asyncio.run(_reserve(closed)), service.BookingClosedError)


def test_concurrent_buyers_never_overbook() -> None:
    asyncio.run(_ensure_default_tenant())
    _, cohort_id = asyncio.run(_make_cohort(seats=3))

    async def race() -> list[Any]:
        return await asyncio.gather(*(_reserve(cohort_id) for _ in range(10)))

    results = asyncio.run(race())
    # Exactly 3 of 10 simultaneous buyers get a seat.
    assert sum(1 for r in results if isinstance(r, int)) == 3


def test_released_seat_reopens_a_full_cohort() -> None:
    asyncio.run(_ensure_default_tenant())
    _, cohort_id = asyncio.run(_make_cohort(seats=1))
    asyncio.run(_reserve(cohort_id))

    async def release() -> None:
        engine = create_async_engine(TEST_DATABASE_URL)
        token = set_current_tenant(DEFAULT_TENANT_ID)
        async with async_sessionmaker(engine)() as s, s.begin():
            await service.release_seat(s, cohort_id)
        reset_current_tenant(token)
        await engine.dispose()

    asyncio.run(release())
    assert asyncio.run(_reserve(cohort_id)) == 0
