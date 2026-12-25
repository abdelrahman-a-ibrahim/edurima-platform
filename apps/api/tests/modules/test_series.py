"""Series of courses: rules and what other modules see (#323)."""

import asyncio
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, update

from edurima.core.errors import BadRequestError, ConflictError, NotFoundError
from edurima.core.tenancy import reset_current_tenant, set_current_tenant
from edurima.core.tenants.models import Tenant
from edurima.modules.catalog import series
from edurima.modules.catalog.models import Course, Series, SeriesCourse
from edurima.modules.catalog.series import CoursePlace
from tests.conftest import requires_db
from tests.modules.test_auth import _ensure_default_tenant
from tests.modules.test_billing import _db
from tests.modules.test_lessons import _course

pytestmark = requires_db


@pytest.fixture(autouse=True)
def _clean() -> None:
    """Start without any series."""
    asyncio.run(_ensure_default_tenant())
    _db(lambda s: s.execute(delete(SeriesCourse)))
    _db(lambda s: s.execute(delete(Series)))


def _series(*courses: UUID, **extra: Any) -> UUID:
    """A draft series with these courses, named level 1, 2, ..."""
    fields = {
        "slug": f"s-{uuid4().hex[:10]}",
        "title_en": "Kubernetes",
        "title_ar": "Kubernetes",
        "summary_en": "All levels.",
        "summary_ar": "كل المستويات.",
        "price_egp_minor": 500_000,
        "price_usd_minor": 10_000,
        **extra,
    }
    info = _db(lambda s: series.create_series(s, fields))
    places = [CoursePlace(c, f"Level {n}", f"المستوى {n}") for n, c in enumerate(courses, 1)]
    if places:
        _db(lambda s: series.set_courses(s, info.id, places))
    return UUID(str(info.id))


def _update(series_id: UUID, **changes: Any) -> Any:
    """Change a series as the admin page will."""
    return _db(lambda s: series.update_series(s, series_id, changes))


def test_courses_stay_in_order_and_can_swap() -> None:
    # Any mix of kinds.
    one, two = _course("live"), _course("recorded")
    series_id = _series(one, two)
    _db(lambda s: series.set_courses(s, series_id, [CoursePlace(two), CoursePlace(one, "Last")]))
    info = _db(lambda s: series.get_series(s, series_id))
    assert [(m.course.id, m.position, m.level_en) for m in info.members] == [
        (two, 1, ""),
        (one, 2, "Last"),
    ]


def test_publishing_needs_two_published_courses_and_summaries() -> None:
    one, two = _course(), _course("workshop")
    with pytest.raises(ConflictError, match="at least two"):
        _update(_series(one), status="published")
    _db(lambda s: s.execute(delete(SeriesCourse)))
    series_id = _series(one, two, summary_ar=" ")
    with pytest.raises(ConflictError, match="summary"):
        _update(series_id, status="published")
    assert _db(series.list_on_sale) == []
    _update(series_id, summary_ar="ملخص", status="published")
    assert [s.id for s in _db(series.list_on_sale)] == [series_id]

    # A published series can't lose the courses that make it one.
    with pytest.raises(ConflictError, match="at least two"):
        _db(lambda s: series.set_courses(s, series_id, [CoursePlace(one)]))
    assert len(_db(lambda s: series.get_series(s, series_id)).members) == 2


def test_an_archived_course_takes_the_series_off_sale() -> None:
    one, two, alone = _course(), _course(), _course()
    series_id = _series(one, two)
    _update(series_id, status="published")
    found = _db(lambda s: series.series_of_courses(s, {two, alone}))
    assert set(found) == {two}
    info, member = found[two]
    assert (info.id, member.level_en) == (series_id, "Level 2")

    _db(lambda s: s.execute(update(Course).where(Course.id == one).values(status="archived")))
    assert _db(series.list_on_sale) == []
    assert _db(lambda s: series.series_of_courses(s, {two})) == {}


def test_wrong_courses_are_refused() -> None:
    one, two, three = _course(), _course(), _course()
    _series(one, two)
    other = _series()
    for places, error in (
        ([three, one], ConflictError),
        ([three, three], BadRequestError),
        ([three, uuid4()], BadRequestError),
    ):
        with pytest.raises(error):
            _db(lambda s, p=places: series.set_courses(s, other, [CoursePlace(c) for c in p]))
    slug = _db(lambda s: series.get_series(s, other)).slug
    with pytest.raises(ConflictError, match="address"):
        _series(slug=slug)


def test_another_tenant_sees_nothing() -> None:
    series_id = _series(_course(), _course())
    _update(series_id, status="published")

    async def as_other(s: Any) -> None:
        """Read as a tenant that owns no series."""
        tenant = Tenant(slug=f"t-{uuid4().hex[:8]}", name="Other")
        s.add(tenant)
        await s.flush()
        token = set_current_tenant(tenant.id)
        try:
            assert await series.list_on_sale(s) == []
            assert await series.list_series(s) == []
            with pytest.raises(NotFoundError):
                await series.get_series(s, series_id)
        finally:
            reset_current_tenant(token)

    _db(as_other)
