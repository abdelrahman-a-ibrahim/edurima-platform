"""One email when a course has a group to book (#371)."""

import asyncio
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from edurima.core.config import Settings
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.core.queue.models import Job
from edurima.main import create_app
from edurima.modules.catalog.models import Course
from edurima.modules.cohorts import alerts
from edurima.modules.cohorts.models import Cohort, CourseAlert
from tests.conftest import requires_db
from tests.modules.test_auth import _ensure_default_tenant
from tests.modules.test_billing import _db, app_settings, student  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort

pytestmark = requires_db


@pytest.fixture(autouse=True)
def _clean() -> None:
    """Start with nobody waiting."""
    asyncio.run(_ensure_default_tenant())
    _db(lambda s: s.execute(delete(CourseAlert)))


@pytest.fixture
def closed_course() -> tuple[UUID, UUID]:
    """A published course whose only group is a draft: (course, group)."""
    _, cohort_id = asyncio.run(_make_cohort())
    course_id = _db(lambda s: s.scalar(select(Cohort.course_id).where(Cohort.id == cohort_id)))
    _set_status(cohort_id, "draft")
    return course_id, cohort_id


def _set_status(cohort_id: UUID, status: str) -> None:
    """Open or close the group."""
    _db(lambda s: s.execute(update(Cohort).where(Cohort.id == cohort_id).values(status=status)))


def _emails(course_id: UUID) -> list[dict[str, Any]]:
    """Payloads of the emails about this course."""
    title = _db(lambda s: s.scalar(select(Course.title_en).where(Course.id == course_id)))
    jobs = _db(lambda s: s.scalars(select(Job).where(Job.kind == "notifications.send_group_open")))
    return [j.payload for j in jobs if j.payload["course_title"] == title]


def test_one_email_when_a_group_opens(
    student: TestClient,  # noqa: F811
    closed_course: tuple[UUID, UUID],
) -> None:
    course_id, cohort_id = closed_course
    url = f"/courses/{course_id}/alert"
    assert student.get(url).json() == {"on": False}
    # Asking twice is asking once.
    assert student.put(url).json() == student.put(url).json() == {"on": True}

    # Nothing to book yet: the request waits.
    assert _db(alerts.send_due) == 0
    assert student.get(url).json() == {"on": True}

    _set_status(cohort_id, "open")
    assert _db(alerts.send_due) == 1
    assert student.get(url).json() == {"on": False}
    # Never told twice about the same request.
    assert _db(alerts.send_due) == 0


def test_the_email_links_to_the_course_and_the_account_can_be_erased(
    student: TestClient,  # noqa: F811
    closed_course: tuple[UUID, UUID],
) -> None:
    course_id, cohort_id = closed_course
    student.put(f"/courses/{course_id}/alert")
    user_id = _db(lambda s: s.scalar(select(CourseAlert.user_id)))
    # The request is personal data: exported, and gone with the account.
    exported = _db(lambda s: export_user_data(s, user_id))
    assert exported["group_alerts"][0]["course_id"] == str(course_id)
    _set_status(cohort_id, "open")
    _db(alerts.send_due)
    slug = _db(lambda s: s.scalar(select(Cohort.slug).where(Cohort.id == cohort_id)))
    links = [e["link"] for e in _emails(course_id)]
    assert any(link.endswith(f"/courses/live/{slug}") for link in links)
    student.put(f"/courses/{course_id}/alert")
    _db(lambda s: erase_user_data(s, user_id))
    assert _db(lambda s: s.scalar(select(CourseAlert.id))) is None


def test_it_can_be_taken_back(
    student: TestClient,  # noqa: F811
    closed_course: tuple[UUID, UUID],
) -> None:
    course_id, cohort_id = closed_course
    student.put(f"/courses/{course_id}/alert")
    assert student.delete(f"/courses/{course_id}/alert").json() == {"on": False}
    _set_status(cohort_id, "open")
    assert _db(alerts.send_due) == 0


def test_needs_a_login_and_a_published_course(
    app_settings: Settings,  # noqa: F811
    student: TestClient,  # noqa: F811
    closed_course: tuple[UUID, UUID],
) -> None:
    course_id, _ = closed_course
    with TestClient(create_app(app_settings)) as visitor:
        assert visitor.put(f"/courses/{course_id}/alert").status_code == 401
    assert student.put(f"/courses/{uuid4()}/alert").status_code == 404
    _db(lambda s: s.execute(update(Course).where(Course.id == course_id).values(status="draft")))
    assert student.put(f"/courses/{course_id}/alert").status_code == 404
