"""Admin endpoints for series of courses (#324)."""

import asyncio
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from edurima.core.config import Settings
from edurima.modules.catalog.models import Series, SeriesCourse
from tests.conftest import requires_db
from tests.modules.test_auth import _ensure_default_tenant
from tests.modules.test_billing import (  # noqa: F401
    _admin_headers,
    _db,
    app_settings,
    student,
)
from tests.modules.test_lessons import _course, _enroll

pytestmark = requires_db


@pytest.fixture(autouse=True)
def _clean() -> None:
    """Start without any series."""
    asyncio.run(_ensure_default_tenant())
    _db(lambda s: s.execute(delete(SeriesCourse)))
    _db(lambda s: s.execute(delete(Series)))


def _body(**extra: Any) -> dict[str, Any]:
    """A valid new series."""
    return {
        "slug": f"s-{uuid4().hex[:10]}",
        "title_en": "Kubernetes",
        "title_ar": "Kubernetes",
        "summary_en": "All levels.",
        "summary_ar": "كل المستويات.",
        "price_egp_minor": 500_000,
        "price_usd_minor": 10_000,
        **extra,
    }


def test_only_admins_manage_series(student: TestClient) -> None:  # noqa: F811
    assert student.get("/admin/series").status_code == 403
    assert student.post("/admin/series", json=_body()).status_code == 403


def test_create_fill_publish_and_audit(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    headers = _admin_headers(app_settings)
    # A status sent on creation is ignored: a series starts as a draft.
    created = student.post("/admin/series", json=_body(status="published"), headers=headers)
    assert created.status_code == 201 and created.json()["status"] == "draft"
    url = f"/admin/series/{created.json()['id']}"

    # Publishing an empty series is refused.
    r = student.patch(url, json={"status": "published"}, headers=headers)
    assert (r.status_code, r.json()["reason"]) == (409, "series_not_ready")

    # Two courses in order, with level names; then it can be published.
    one, two = _course("live"), _course()
    places = [{"course_id": str(two), "level_en": " Level 1 "}, {"course_id": str(one)}]
    r = student.put(f"{url}/courses", json={"courses": places}, headers=headers)
    assert [(c["course_id"], c["level_en"]) for c in r.json()["courses"]] == [
        (str(two), "Level 1"),
        (str(one), ""),
    ]
    # The title is sent but unchanged, so it stays out of the audit log.
    changes = {"status": "published", "price_egp_minor": 1, "title_en": "Kubernetes"}
    r = student.patch(url, json=changes, headers=headers)
    assert r.json()["on_sale"] is True

    # The list and the detail page show the same series.
    assert student.get("/admin/series", headers=headers).json() == [r.json()]
    assert student.get(url, headers=headers).json() == r.json()

    # Every change is in the audit log, newest first, with old and new values.
    log = student.get(
        "/admin/audit-log",
        params={"target_type": "series", "target_id": created.json()["id"]},
        headers=headers,
    ).json()
    assert [e["action"] for e in log] == ["series.update", "series.courses", "series.create"]
    assert log[0]["before"] == {"price_egp_minor": 500_000, "status": "draft"}
    assert [c["level_en"] for c in log[1]["after"]["courses"]] == ["Level 1", ""]


def test_a_course_of_another_series_is_refused(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    headers = _admin_headers(app_settings)
    body = {"courses": [{"course_id": str(_course())}]}
    first, second = (
        student.post("/admin/series", json=_body(), headers=headers).json()["id"] for _ in range(2)
    )
    assert (
        student.put(f"/admin/series/{first}/courses", json=body, headers=headers).status_code == 200
    )
    r = student.put(f"/admin/series/{second}/courses", json=body, headers=headers)
    assert (r.status_code, r.json()["reason"]) == (409, "course_in_series")


def test_removing_a_course_keeps_the_students_access(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    headers = _admin_headers(app_settings)
    course_id = _course()
    _enroll(student, course_id)
    series_id = student.post("/admin/series", json=_body(), headers=headers).json()["id"]
    for courses in ([{"course_id": str(course_id)}], []):
        r = student.put(
            f"/admin/series/{series_id}/courses", json={"courses": courses}, headers=headers
        )
        assert len(r.json()["courses"]) == len(courses)
    assert student.get(f"/me/courses/{course_id}").status_code == 200
