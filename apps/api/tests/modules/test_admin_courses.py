"""Admin management of courses (#213)."""

import asyncio
from uuid import uuid4

from fastapi.testclient import TestClient

from edurima.core.config import Settings
from edurima.main import create_app
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, app_settings, student  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort

pytestmark = requires_db


def _course(**extra: object) -> dict[str, object]:
    """A valid new-course body."""
    return {
        "slug": f"mcp-{uuid4().hex[:8]}",
        "title_en": "Build an MCP server",
        "title_ar": "ابنِ خادم MCP",
        "price_egp_minor": 150000,
        "price_usd_minor": 3500,
        **extra,
    }


def test_students_cannot_manage_courses(student: TestClient) -> None:  # noqa: F811
    assert student.post("/admin/courses", json=_course()).status_code == 403


def test_create_publish_and_use_a_course_without_the_database(
    app_settings: Settings,  # noqa: F811
) -> None:
    headers = _admin_headers(app_settings)
    with TestClient(create_app(app_settings)) as admin:
        # Created as a draft.
        course = admin.post("/admin/courses", json=_course(), headers=headers).json()
        assert course["status"] == "draft" and course["cohort_count"] == 0

        def patch(body: dict[str, object]):
            return admin.patch(f"/admin/courses/{course['id']}", json=body, headers=headers)

        # Publishing needs summaries in both languages.
        assert patch({"status": "published"}).json()["reason"] == "missing_summary"
        r = patch(
            {
                "summary_en": "Hands-on in 2 hours.",
                "summary_ar": "عملي في ساعتين.",
                "status": "published",
            }
        )
        assert r.json()["status"] == "published"

        # It shows up in the picker, and a cohort can be created on it.
        assert course["id"] in {
            c["id"] for c in admin.get("/admin/courses", headers=headers).json()
        }
        cohort = admin.post(
            "/admin/cohorts",
            json={
                "course_id": course["id"],
                "slug": f"mcp-dec-{uuid4().hex[:6]}",
                "name_en": "20 December 2026 group",
                "name_ar": "مجموعة 20 ديسمبر 2026",
                "starts_on": "2027-02-01",
                "seat_limit": 15,
            },
            headers=headers,
        )
        assert cohort.status_code == 201

        # With a cohort, the course can't change kind; other edits are fine.
        assert patch({"kind": "recorded"}).json()["reason"] == "has_cohorts"
        assert patch({"price_egp_minor": 120000}).json()["price_egp_minor"] == 120000
        assert (
            admin.get(f"/admin/courses/{course['id']}", headers=headers).json()["cohort_count"] == 1
        )


def test_course_validation(app_settings: Settings) -> None:  # noqa: F811
    headers = _admin_headers(app_settings)
    asyncio.run(_make_cohort())
    with TestClient(create_app(app_settings)) as admin:
        first = admin.post("/admin/courses", json=_course(), headers=headers).json()
        dup = admin.post("/admin/courses", json=_course(slug=first["slug"]), headers=headers)
        assert dup.json()["reason"] == "slug_taken"
        assert (
            admin.post(
                "/admin/courses", json=_course(price_egp_minor=-1), headers=headers
            ).status_code
            == 422
        )
        assert (
            admin.post("/admin/courses", json=_course(kind="podcast"), headers=headers).status_code
            == 422
        )
