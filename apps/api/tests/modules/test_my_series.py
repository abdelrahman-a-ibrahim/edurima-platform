"""The student's own series on "My learning" (#328)."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from edurima.core.config import DEFAULT_TENANT_ID
from edurima.modules.auth.models import User
from edurima.modules.catalog import series
from edurima.modules.catalog.models import Course, Series, SeriesCourse
from edurima.modules.cohorts.models import CohortSession
from edurima.modules.learning.models import Enrollment, LessonProgress
from tests.conftest import requires_db
from tests.modules.test_auth import _ensure_default_tenant
from tests.modules.test_billing import _db, app_settings, student  # noqa: F401
from tests.modules.test_lessons import _add, _course, _enroll, _lesson
from tests.modules.test_series_sales import _group, _series

pytestmark = requires_db


@pytest.fixture(autouse=True)
def _clean() -> None:
    """Start without any series."""
    asyncio.run(_ensure_default_tenant())
    _db(lambda s: s.execute(delete(SeriesCourse)))
    _db(lambda s: s.execute(delete(Series)))


def _user_id(client: TestClient) -> UUID:
    """The logged-in student."""
    email = client.get("/me").json()["email"]
    user_id: UUID = _db(lambda s: s.scalar(select(User.id).where(User.email == email)))
    return user_id


def _mine(client: TestClient) -> Any:
    """The student's only series."""
    [mine] = client.get("/me/series").json()
    return mine


def test_progress_and_next_course(student: TestClient) -> None:  # noqa: F811
    user_id = _user_id(student)
    # A live course with one of two lectures over, and a finished recorded one.
    group, live = _group()
    _add(Enrollment(tenant_id=DEFAULT_TENANT_ID, user_id=user_id, cohort_id=group))
    past = datetime.now(UTC) - timedelta(days=1)
    _db(
        lambda s: s.execute(
            update(CohortSession)
            .where(CohortSession.cohort_id == group, CohortSession.position == 1)
            .values(starts_at=past)
        )
    )
    _db(
        lambda s: s.execute(
            update(CohortSession)
            .where(CohortSession.cohort_id == group, CohortSession.position == 2)
            .values(starts_at=datetime.now(UTC) + timedelta(days=7))
        )
    )
    recorded = _course()
    lesson = _lesson(recorded, None)
    _enroll(student, recorded)
    _add(
        LessonProgress(
            tenant_id=DEFAULT_TENANT_ID, user_id=user_id, lesson_id=lesson, completed_at=past
        )
    )
    _series(recorded, live)

    mine = _mine(student)
    assert [(c["percent"], c["owned"], c["cohort_ids"]) for c in mine["courses"]] == [
        (100, True, []),
        (50, True, [str(group)]),
    ]
    assert (mine["percent"], mine["next_course_id"]) == (75, str(live))


def test_missing_courses_say_whether_they_can_be_bought(
    student: TestClient,  # noqa: F811
) -> None:
    owned, on_sale, empty = _course(), _course(), _course()
    _lesson(on_sale, None)
    _enroll(student, owned)
    _, open_live = _group()
    _, full_live = _group(cohort_status="full")
    _series(owned, on_sale, empty, open_live, full_live)

    missing = _mine(student)["courses"][1:]
    assert [c["on_sale"] for c in missing] == [True, False, True, False]
    assert [bool(c["group_slug"]) for c in missing] == [False, False, True, False]
    assert not any(c["owned"] for c in missing)


def test_only_series_with_a_course_of_the_student(student: TestClient) -> None:  # noqa: F811
    owned, other = _course(), _course()
    series_id = _series(owned, other)
    assert student.get("/me/series").json() == []
    _enroll(student, owned)

    # An archived series keeps grouping, and unpublished courses stay private.
    _db(lambda s: series.update_series(s, UUID(series_id), {"status": "archived"}))
    _db(lambda s: s.execute(update(Course).where(Course.id == other).values(status="draft")))
    mine = _mine(student)
    assert mine["on_sale"] is False
    assert [c["id"] for c in mine["courses"]] == [str(owned)]
