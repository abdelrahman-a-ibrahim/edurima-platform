"""Recorded courses on sale (#30): catalog, checkout, and lessons from a live group."""

import asyncio
from typing import Any
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import Settings
from edurima.core.queue.models import Job
from edurima.core.storage import MemoryStorage
from edurima.modules.billing import service
from edurima.modules.catalog.models import Course
from edurima.modules.cohorts.models import Cohort, CohortSession
from edurima.modules.media.models import Video
from tests.conftest import AGREED, requires_db
from tests.modules.test_billing import _admin_headers, _db, app_settings, student  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_lessons import _clean, _course, _lesson, _video, admin  # noqa: F401

pytestmark = requires_db


def _for_sale(client: TestClient, price: int = 150_000) -> UUID:
    """A published recorded course with one lesson."""
    course_id = _course()
    _lesson(course_id, _video(client))
    _db(
        lambda s: s.execute(
            update(Course).where(Course.id == course_id).values(price_egp_minor=price)
        )
    )
    return course_id


def _buy(client: TestClient, **body: Any) -> Any:
    """POST /checkout with a fresh key."""
    return client.post(
        "/checkout", json={"terms": AGREED, **body}, headers={"Idempotency-Key": uuid4().hex}
    )


def _slug(course_id: UUID) -> str:
    """The course's address."""
    slug: str = _db(lambda s: s.scalar(select(Course.slug).where(Course.id == course_id)))
    return slug


def test_buying_a_recorded_course(student: TestClient) -> None:  # noqa: F811
    course_id = _for_sale(student)
    # A client-sent price is ignored.
    order = _buy(student, course_id=str(course_id), amount_minor=1).json()
    assert (order["item_type"], order["amount_minor"], order["status"]) == (
        "course",
        150_000,
        "pending",
    )
    assert (order["item"]["slug"], order["item"]["name_en"]) == (_slug(course_id), "")
    # Asking again returns the same order; the course is closed until it is paid.
    assert _buy(student, course_id=str(course_id)).json()["id"] == order["id"]
    assert student.get("/me/courses").json() == []

    order_id = UUID(order["id"])
    assert _db(lambda s: service.mark_paid(s, order_id, provider_ref=None)) is True
    assert _db(lambda s: service.mark_paid(s, order_id, provider_ref=None)) is False
    assert [c["id"] for c in student.get("/me/courses").json()] == [str(course_id)]
    assert _buy(student, course_id=str(course_id)).json()["code"] == "already_enrolled"

    # The emails say it is a course, without a group.
    number = service.order_number(order_id)
    payloads = _db(
        lambda s: s.scalars(select(Job.payload).where(Job.payload["order_number"].astext == number))
    )
    for payload in payloads:
        assert (payload["item_type"], payload["cohort_name"]) == ("course", "")


def test_an_unpaid_order_expires_and_a_late_payment_still_works(
    student: TestClient,  # noqa: F811
) -> None:
    from datetime import UTC, datetime, timedelta

    from edurima.modules.billing.models import Order

    course_id = _for_sale(student)
    order_id = UUID(_buy(student, course_id=str(course_id)).json()["id"])
    past = datetime.now(UTC) - timedelta(minutes=1)
    _db(lambda s: s.execute(update(Order).where(Order.id == order_id).values(expires_at=past)))
    _db(service.expire_stale_orders)
    assert student.get(f"/orders/{order_id}").json()["status"] == "expired"
    assert _db(lambda s: service.mark_paid(s, order_id, provider_ref=None)) is True
    assert len(student.get("/me/courses").json()) == 1


def test_only_courses_on_sale_can_be_bought(student: TestClient) -> None:  # noqa: F811
    empty, live, draft = _course(), _course("live"), _for_sale(student)
    _db(lambda s: s.execute(update(Course).where(Course.id == draft).values(status="draft")))
    for course_id in (empty, live, draft, uuid4()):
        assert _buy(student, course_id=str(course_id)).status_code == 404
    # Exactly one item per order.
    assert _buy(student).status_code == 422
    assert _buy(student, course_id=str(draft), cohort_id=str(live)).status_code == 422


def test_catalog_shows_the_outline_but_no_ids(student: TestClient) -> None:  # noqa: F811
    course_id, empty = _for_sale(student), _course()
    listed = {c["id"]: c for c in student.get("/catalog/recorded-courses").json()}
    assert listed[str(course_id)]["lesson_count"] == 1
    assert str(empty) not in listed
    page = student.get(f"/catalog/recorded-courses/{_slug(course_id)}").json()
    assert set(page["lessons"][0]) == {
        "position",
        "title_en",
        "title_ar",
        "duration_seconds",
        "release_at",
        "app_only",
    }
    assert student.get(f"/catalog/recorded-courses/{_slug(empty)}").status_code == 404


def test_a_live_group_becomes_a_recorded_course(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    course_id = _course()
    url = f"/admin/courses/{course_id}/lessons/from-cohort"
    body = {"cohort_id": str(cohort_id)}
    assert student.post(url, json=body).status_code == 403
    student.headers.update(_admin_headers(app_settings))
    assert student.post(url, json=body).json()["reason"] == "no_recordings"

    # The first lecture has a recording; its file is in the bucket.
    storage = student.app.state.storage  # type: ignore[attr-defined]
    assert isinstance(storage, MemoryStorage)
    key = f"tenants/x/recordings/{uuid4()}.mp4"
    storage.put(key, b"mp4", "video/mp4")
    lecture = _db(
        lambda s: s.scalar(
            select(CohortSession.id)
            .where(CohortSession.cohort_id == cohort_id)
            .order_by(CohortSession.position)
            .limit(1)
        )
    )
    _db(
        lambda s: s.execute(
            update(CohortSession).where(CohortSession.id == lecture).values(recording_key=key)
        )
    )
    # The live course is app-only, so the copy of its recording is too (#170).
    live = select(Cohort.course_id).where(Cohort.id == cohort_id).scalar_subquery()
    _db(lambda s: s.execute(update(Course).where(Course.id == live).values(app_only=True)))
    [lesson] = student.post(url, json=body).json()
    assert lesson["video_status"] == "uploaded" and lesson["app_only"] is True
    # Repeating adds nothing.
    assert len(student.post(url, json=body).json()) == 1

    # The video is waiting for the transcoder. Deleting it leaves the lecture's file.
    video = _db(lambda s: s.scalar(select(Video).where(Video.source_key == key)))
    assert (video.status, video.source_bytes) == ("uploaded", 3)
    student.delete(f"/admin/lessons/{lesson['id']}")
    assert student.delete(f"/admin/videos/{video.id}").status_code in (200, 204)
    prefixes = _db(
        lambda s: s.scalars(
            select(Job.payload["prefix"].astext).where(Job.kind == "media.delete_video_files")
        )
    )
    assert not any(key.startswith(prefix) for prefix in prefixes)
