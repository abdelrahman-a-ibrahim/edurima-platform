"""Courses for ages 9 to 17 (#370): profile, curriculum, and staying apart from adults' courses."""

import asyncio
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from edurima.core.config import Settings
from edurima.main import create_app
from tests.conftest import requires_db
from tests.modules.test_admin_courses import _course
from tests.modules.test_auth import _ensure_default_tenant
from tests.modules.test_billing import (  # noqa: F401
    _admin_headers,
    _db,
    app_settings,
    student,
)

pytestmark = requires_db

PROFILE = {
    "subject": "ai",
    "age_min": 12,
    "age_max": 14,
    "needs_en": "Basic Python.",
    "needs_ar": "أساسيات Python.",
    "project_en": "A small chatbot.",
    "project_ar": "بوت محادثة صغير.",
}
UNITS = {
    "units": [
        {"title_en": "How a model learns", "title_ar": "كيف يتعلم النموذج", "body_en": "Data."},
        {"title_en": "Clear requests", "title_ar": "طلبات واضحة"},
    ]
}


@pytest.fixture
def admin(app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    """A client that sends an admin's login."""
    asyncio.run(_ensure_default_tenant())
    with TestClient(create_app(app_settings), headers=_admin_headers(app_settings)) as client:
        yield client


def _new(admin: TestClient, **extra: Any) -> dict[str, Any]:
    """A course ready to publish."""
    body = _course(summary_en="Learn by building.", summary_ar="تعلّم بالتطبيق.", **extra)
    r = admin.post("/admin/courses", json=body)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def _publish(admin: TestClient, course: dict[str, Any], status: str = "published") -> Any:
    """Change its status."""
    return admin.patch(f"/admin/courses/{course['id']}", json={"status": status})


def _listed(admin: TestClient) -> dict[str, Any]:
    """The public section, by course id."""
    return {c["id"]: c for c in admin.get("/catalog/young-courses").json()}


def _group(admin: TestClient, course: dict[str, Any]) -> Any:
    """Add a draft group to a course."""
    body = {
        "course_id": course["id"],
        "slug": f"young-{uuid4().hex[:8]}",
        "name_en": "January group",
        "name_ar": "مجموعة يناير",
        "starts_on": "2027-02-01",
        "seat_limit": 5,
    }
    r = admin.post("/admin/cohorts", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_a_course_moves_to_the_young_section_with_its_curriculum(admin: TestClient) -> None:
    course = _new(admin)
    url = f"/admin/courses/{course['id']}"
    assert admin.get(f"{url}/young").json() == {"profile": None, "units": []}
    saved = admin.put(f"{url}/young", json=PROFILE).json()
    assert saved["profile"]["subject"] == "ai" and saved["profile"]["secondary"] is False
    assert admin.get(url).json()["audience"] == "young"

    # Parents decide by the curriculum: no curriculum, no page.
    assert _publish(admin, course).json()["reason"] == "missing_units"
    assert [u["title_en"] for u in admin.put(f"{url}/units", json=UNITS).json()["units"]] == [
        "How a model learns",
        "Clear requests",
    ]
    assert course["id"] not in _listed(admin)
    assert _publish(admin, course).status_code == 200

    card = _listed(admin)[course["id"]]
    assert (card["age_min"], card["age_max"], card["unit_count"]) == (12, 14, 2)
    # No open group yet: people read it, and can't buy.
    assert card["available"] is False
    page = admin.get(f"/catalog/young-courses/{course['slug']}").json()
    assert page["project_ar"] == "بوت محادثة صغير." and page["groups"] == []
    assert page["units"][0]["body_en"] == "Data."

    # A published course never loses its whole curriculum.
    assert admin.put(f"{url}/units", json={"units": []}).json()["reason"] == "missing_units"
    # The units can change places.
    swapped = {"units": UNITS["units"][::-1]}
    assert admin.put(f"{url}/units", json=swapped).json()["units"][0]["title_en"] == (
        "Clear requests"
    )


def test_young_courses_stay_out_of_the_adults_catalog(admin: TestClient) -> None:
    course = _new(admin, kind="recorded")
    url = f"/admin/courses/{course['id']}"
    admin.put(f"{url}/young", json=PROFILE)
    admin.put(f"{url}/units", json=UNITS)
    _publish(admin, course)
    assert admin.get(f"/catalog/recorded-courses/{course['slug']}").status_code == 404
    # A series is for adults.
    row = {
        "slug": f"s-{uuid4().hex[:8]}",
        "title_en": "S",
        "title_ar": "س",
        "price_egp_minor": 1,
        "price_usd_minor": 1,
    }
    series = admin.post("/admin/series", json=row).json()
    r = admin.put(
        f"/admin/series/{series['id']}/courses", json={"courses": [{"course_id": course["id"]}]}
    )
    assert r.json()["reason"] == "young_course"


def test_a_course_on_sale_to_adults_is_hidden_when_it_becomes_young(admin: TestClient) -> None:
    course = _new(admin)
    url = f"/admin/courses/{course['id']}"
    _publish(admin, course)
    admin.put(f"{url}/young", json=PROFILE)
    assert admin.get(url).json()["status"] == "draft"
    # And back: a draft for adults, with its curriculum kept.
    assert admin.delete(f"{url}/young").status_code == 204
    assert admin.delete(f"{url}/young").status_code == 204
    assert admin.get(url).json()["audience"] == "adult"


def test_a_course_with_groups_cannot_change_its_audience(admin: TestClient) -> None:
    adult = _new(admin)
    _group(admin, adult)
    r = admin.put(f"/admin/courses/{adult['id']}/young", json=PROFILE)
    assert r.json()["reason"] == "has_cohorts"
    young = _new(admin)
    admin.put(f"/admin/courses/{young['id']}/young", json=PROFILE)
    _group(admin, young)
    r = admin.delete(f"/admin/courses/{young['id']}/young")
    assert r.json()["reason"] == "has_cohorts"
    # The profile itself can still change.
    changed = {**PROFILE, "age_max": 17, "secondary": True}
    assert admin.put(f"/admin/courses/{young['id']}/young", json=changed).status_code == 200


@pytest.mark.parametrize(
    "change", [{"age_min": 8}, {"age_max": 18}, {"age_min": 15}, {"subject": "music"}]
)
def test_impossible_profiles_are_refused(admin: TestClient, change: dict[str, Any]) -> None:
    course = _new(admin)
    r = admin.put(f"/admin/courses/{course['id']}/young", json={**PROFILE, **change})
    assert r.status_code == 422


def test_only_admins_manage_it_and_changes_are_audited(
    admin: TestClient,
    student: TestClient,  # noqa: F811
) -> None:
    course = _new(admin)
    url = f"/admin/courses/{course['id']}"
    assert student.get(f"{url}/young").status_code == 403
    assert student.put(f"{url}/young", json=PROFILE).status_code == 403
    assert student.put(f"{url}/units", json=UNITS).status_code == 403
    admin.put(f"{url}/young", json=PROFILE)
    admin.put(f"{url}/units", json=UNITS)
    log = admin.get("/admin/audit-log", params={"target_id": course["id"]}).json()
    assert log[0]["after"] == {"units": ["How a model learns", "Clear requests"]}
    assert log[1]["after"]["audience"] == "young"
