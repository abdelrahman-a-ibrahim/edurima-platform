"""Series in the public catalog (#325)."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from edurima.core.config import Settings
from edurima.main import create_app
from edurima.modules.catalog import series
from edurima.modules.catalog.models import Course, Series, SeriesCourse
from edurima.modules.catalog.series import CoursePlace
from edurima.modules.cohorts.models import Cohort
from tests.conftest import requires_db
from tests.modules.test_auth import _ensure_default_tenant
from tests.modules.test_billing import _db, app_settings  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_lessons import _course, _lesson

pytestmark = requires_db


@pytest.fixture(autouse=True)
def _clean() -> None:
    """Start without any series."""
    asyncio.run(_ensure_default_tenant())
    _db(lambda s: s.execute(delete(SeriesCourse)))
    _db(lambda s: s.execute(delete(Series)))


@pytest.fixture
def client(app_settings: Settings) -> Any:  # noqa: F811
    """A visitor who isn't logged in."""
    with TestClient(create_app(app_settings)) as visitor:
        yield visitor


def _group(**extra: Any) -> tuple[str, UUID]:
    """A live group; returns its slug and its course."""
    slug, cohort_id = asyncio.run(_make_cohort(**extra))
    return slug, _db(lambda s: s.scalar(select(Cohort.course_id).where(Cohort.id == cohort_id)))


def _publish(*courses: UUID) -> str:
    """A published series of these courses at EGP 4,000; returns its slug."""
    slug = f"s-{uuid4().hex[:10]}"
    fields = {
        "slug": slug,
        "title_en": "Kubernetes",
        "title_ar": "Kubernetes",
        "summary_en": "All levels.",
        "summary_ar": "كل المستويات.",
        "price_egp_minor": 400_000,
        "price_usd_minor": 10_000,
    }
    info = _db(lambda s: series.create_series(s, fields))
    places = [CoursePlace(c, f"Level {n}", f"المستوى {n}") for n, c in enumerate(courses, 1)]
    _db(lambda s: series.set_courses(s, info.id, places))
    _db(lambda s: series.update_series(s, info.id, {"status": "published"}))
    return slug


def test_page_shows_courses_groups_and_both_prices(client: TestClient) -> None:
    # The live course costs 5,000, but its open group costs 3,000.
    group, live = _group(price_override=300_000)
    recorded = _course()
    _lesson(recorded, None)
    _db(
        lambda s: s.execute(
            update(Course).where(Course.id == recorded).values(price_egp_minor=200_000)
        )
    )
    slug = _publish(live, recorded)

    page = client.get(f"/catalog/series/{slug}").json()
    assert [(c["level_en"], c["kind"], c["available"]) for c in page["courses"]] == [
        ("Level 1", "live", True),
        ("Level 2", "recorded", True),
    ]
    assert [g["slug"] for g in page["courses"][0]["groups"]] == [group]
    assert page["separate_price"]["egp_minor"] == 500_000
    assert (page["price"]["egp_minor"], page["available"]) == (400_000, True)

    # The card carries the same numbers, without the courses.
    card = client.get("/catalog/series").json()[0]
    assert card == {k: page[k] for k in card} and "courses" not in card


def test_courses_carry_a_badge(client: TestClient) -> None:
    group, live = _group()
    recorded, alone = _course(), _course()
    for course in (recorded, alone):
        _lesson(course, None)
    slug = _publish(live, recorded)

    # On the group's page and on the recorded course's card.
    badge = client.get(f"/catalog/cohorts/{group}").json()["series"]
    assert (badge["slug"], badge["level_en"], badge["title_en"]) == (slug, "Level 1", "Kubernetes")
    cards = {c["id"]: c["series"] for c in client.get("/catalog/recorded-courses").json()}
    assert cards[str(recorded)]["level_en"] == "Level 2"
    # A standalone course has none.
    assert cards[str(alone)] is None


def test_a_series_is_not_available_while_one_course_is_not(client: TestClient) -> None:
    # A full group, one whose booking closed, and a recorded course without lessons.
    _, full = _group(cohort_status="full")
    _, closed = _group(first_lecture_at=datetime.now(UTC) + timedelta(minutes=10))
    page = client.get(f"/catalog/series/{_publish(full, closed, _course())}").json()
    assert [c["available"] for c in page["courses"]] == [False, False, False]
    assert page["available"] is False


def test_only_series_on_sale_are_public(client: TestClient) -> None:
    group, live = _group()
    other = _course()
    slug = _publish(live, other)
    # Archiving one course hides the series and the badges.
    _db(lambda s: s.execute(update(Course).where(Course.id == other).values(status="archived")))
    assert client.get("/catalog/series").json() == []
    assert client.get(f"/catalog/series/{slug}").status_code == 404
    assert client.get(f"/catalog/cohorts/{group}").json()["series"] is None
