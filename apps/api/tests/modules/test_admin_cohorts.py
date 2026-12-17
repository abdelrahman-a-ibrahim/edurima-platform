"""Admin management of cohorts and lectures (#113)."""

import asyncio
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import Settings
from edurima.main import create_app
from edurima.modules.cohorts.models import Cohort
from tests.conftest import requires_db
from tests.modules.test_billing import (  # noqa: F401
    _admin_headers,
    _buy,
    _db,
    _student,
    app_settings,
    student,
)
from tests.modules.test_catalog_and_seats import _make_cohort

pytestmark = requires_db


def _course_id() -> UUID:
    """A published course to attach new cohorts to (made via the existing helper)."""
    _, cohort_id = asyncio.run(_make_cohort())
    return _db(lambda s: s.scalar(select(Cohort.course_id).where(Cohort.id == cohort_id)))


def _new_cohort(admin: TestClient, headers: dict[str, str], course_id: UUID, **extra: object):
    """POST a valid new cohort; returns the response."""
    body = {
        "course_id": str(course_id),
        "slug": f"test-{uuid4().hex[:8]}",
        "name_en": "Kubernetes, 7 March 2027 group",
        "name_ar": "Kubernetes، مجموعة 7 مارس 2027",
        "starts_on": "2027-03-07",
        "timezone": "Africa/Cairo",
        "seat_limit": 20,
        **extra,
    }
    return admin.post("/admin/cohorts", json=body, headers=headers)


def test_students_cannot_use_admin_endpoints(student: TestClient) -> None:  # noqa: F811
    assert student.get("/admin/cohorts").status_code == 403
    assert student.get("/admin/courses").status_code == 403


def test_create_schedule_and_publish_a_cohort_without_the_database(
    app_settings: Settings,  # noqa: F811
) -> None:
    headers = _admin_headers(app_settings)
    course_id = _course_id()
    with TestClient(create_app(app_settings)) as admin:
        # The course appears in the picker.
        assert str(course_id) in {
            c["id"] for c in admin.get("/admin/courses", headers=headers).json()
        }

        # 1. Created as a draft, invisible to the public catalog.
        cohort = _new_cohort(admin, headers, course_id).json()
        assert cohort["status"] == "draft" and cohort["sessions"] == []
        assert admin.get(f"/catalog/cohorts/{cohort['slug']}").status_code == 404

        # 2. Can't publish without lectures.
        r = admin.patch(f"/admin/cohorts/{cohort['id']}", json={"status": "open"}, headers=headers)
        assert (r.status_code, r.json()["reason"]) == (409, "no_lectures")

        # 3. Lectures added out of order are numbered by start time.
        for title, when in (
            ("Second", "2027-03-14T18:00:00+02:00"),
            ("First", "2027-03-07T18:00:00+02:00"),
        ):
            r = admin.post(
                f"/admin/cohorts/{cohort['id']}/sessions",
                json={
                    "title_en": title,
                    "title_ar": title,
                    "starts_at": when,
                    "duration_minutes": 120,
                },
                headers=headers,
            )
            assert r.status_code == 201
        lectures = r.json()["sessions"]
        assert [(s["position"], s["title_en"]) for s in lectures] == [(1, "First"), (2, "Second")]

        # 4. Publish: now on the public catalog with both lectures.
        r = admin.patch(f"/admin/cohorts/{cohort['id']}", json={"status": "open"}, headers=headers)
        assert r.json()["status"] == "open"
        public = admin.get(f"/catalog/cohorts/{cohort['slug']}").json()
        assert len(public["sessions"]) == 2

        # 5. Moving a lecture renumbers; cancelling keeps it listed as cancelled.
        second = lectures[1]["id"]
        r = admin.patch(
            f"/admin/sessions/{second}",
            json={"starts_at": "2027-03-01T18:00:00+02:00"},
            headers=headers,
        )
        assert [s["title_en"] for s in r.json()["sessions"]] == ["Second", "First"]
        r = admin.patch(f"/admin/sessions/{second}", json={"status": "cancelled"}, headers=headers)
        assert r.json()["sessions"][0]["status"] == "cancelled"


def test_rules_protect_booked_cohorts(app_settings: Settings) -> None:  # noqa: F811
    headers = _admin_headers(app_settings)
    course_id = _course_id()
    with TestClient(create_app(app_settings)) as admin:
        cohort = _new_cohort(admin, headers, course_id, seat_limit=5).json()
        r = admin.post(
            f"/admin/cohorts/{cohort['id']}/sessions",
            json={"title_en": "A", "title_ar": "أ", "starts_at": "2027-03-07T18:00:00+02:00"},
            headers=headers,
        )
        lecture = r.json()["sessions"][0]["id"]
        # Two seats get booked.
        _db(
            lambda s: s.execute(
                update(Cohort).where(Cohort.id == UUID(cohort["id"])).values(seats_taken=2)
            )
        )

        def patch(body: dict[str, object]):
            return admin.patch(f"/admin/cohorts/{cohort['id']}", json=body, headers=headers)

        # Seat limit can't go below booked seats; booked cohorts can't go back to draft.
        assert patch({"seat_limit": 1}).json()["reason"] == "below_seats_taken"
        assert patch({"status": "open"}).json()["status"] == "open"
        assert patch({"status": "draft"}).json()["reason"] == "has_students"
        # Exactly full -> "full"; lectures of booked cohorts are cancelled, not deleted.
        assert patch({"seat_limit": 2}).json()["status"] == "full"
        assert (
            admin.delete(f"/admin/sessions/{lecture}", headers=headers).json()["reason"]
            == "has_students"
        )


def test_validation(app_settings: Settings) -> None:  # noqa: F811
    headers = _admin_headers(app_settings)
    course_id = _course_id()
    with TestClient(create_app(app_settings)) as admin:
        first = _new_cohort(admin, headers, course_id).json()
        # Duplicate address, unknown time zone, bad slug, naive datetime.
        assert (
            _new_cohort(admin, headers, course_id, slug=first["slug"]).json()["reason"]
            == "slug_taken"
        )
        assert _new_cohort(admin, headers, course_id, timezone="Mars/Olympus").status_code == 422
        assert _new_cohort(admin, headers, course_id, slug="Bad Slug!").status_code == 422
        r = admin.post(
            f"/admin/cohorts/{first['id']}/sessions",
            json={"title_en": "A", "title_ar": "أ", "starts_at": "2027-03-07T18:00:00"},
            headers=headers,
        )
        assert r.status_code == 422


def test_workshop_has_one_session_is_filtered_and_can_be_bought(
    app_settings: Settings,  # noqa: F811
) -> None:
    """A workshop (#194): created like a course, one lecture only, own catalog tab, buyable."""
    headers = _admin_headers(app_settings)
    with TestClient(create_app(app_settings)) as admin:
        # 1. A workshop course, published straight away.
        course = admin.post(
            "/admin/courses",
            json={
                "slug": f"mcp-{uuid4().hex[:8]}",
                "kind": "workshop",
                "title_en": "Build an MCP server",
                "title_ar": "Build an MCP server",
                "summary_en": "Two hours, hands-on.",
                "summary_ar": "ساعتان من التطبيق العملي.",
                "price_egp_minor": 50000,
                "price_usd_minor": 2000,
                "status": "published",
            },
            headers=headers,
        )
        assert course.status_code == 201, course.text
        cohort = _new_cohort(admin, headers, UUID(course.json()["id"]), seat_limit=30).json()

        # 2. One session is allowed; a second is refused.
        def add(when: str):
            return admin.post(
                f"/admin/cohorts/{cohort['id']}/sessions",
                json={"title_en": "Live", "title_ar": "مباشر", "starts_at": when},
                headers=headers,
            )

        assert add("2027-03-07T18:00:00+02:00").status_code == 201
        second = add("2027-03-08T18:00:00+02:00")
        assert (second.status_code, second.json()["reason"]) == (409, "workshop_single_session")
        admin.patch(f"/admin/cohorts/{cohort['id']}", json={"status": "open"}, headers=headers)

        # 3. The workshops tab lists it; the live-courses tab doesn't.
        def slugs(kind: str) -> set[str]:
            items: list[dict[str, str]] = []
            cursor = None
            while True:
                params = {"kind": kind, "limit": 50} | ({"cursor": cursor} if cursor else {})
                page = admin.get("/catalog/cohorts", params=params).json()
                items += page["items"]
                if not (cursor := page["next_cursor"]):
                    return {i["slug"] for i in items if i["kind"] == kind}

        assert cohort["slug"] in slugs("workshop")
        assert cohort["slug"] not in slugs("live")
        detail = admin.get(f"/catalog/cohorts/{cohort['slug']}").json()
        assert detail["kind"] == "workshop" and len(detail["sessions"]) == 1

    # 4. Bought like any cohort.
    buyer = _student(app_settings)
    order = _buy(buyer, UUID(cohort["id"]))
    assert order.status_code == 201 and order.json()["amount_minor"] == 50000
