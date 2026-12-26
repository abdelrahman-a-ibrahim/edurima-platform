"""Recorded courses for ages 9 to 17 (#403): their page, buying, and the copy of a live course."""

import asyncio
from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.main import create_app
from edurima.modules.admin.models import AuditEntry
from edurima.modules.billing.models import Order
from edurima.modules.catalog.models import Course, YoungProfile
from edurima.modules.learning.models import Enrollment
from edurima.modules.notifications.render import render
from tests.conftest import AGREED, requires_db
from tests.modules.test_auth import _ensure_default_tenant
from tests.modules.test_billing import _admin_headers, _db, app_settings
from tests.modules.test_family import _add, _login
from tests.modules.test_lessons import _course as _recorded
from tests.modules.test_lessons import _lesson, _video
from tests.modules.test_waitlist import make_student
from tests.modules.test_young_courses import PROFILE, UNITS, _listed, _new, _publish
from tests.modules.test_young_places import _jobs, _pay, _reason
from tests.test_notifications import CONTEXTS

pytestmark = requires_db

__all__ = ["app_settings", "make_student"]  # fixtures, re-used


@pytest.fixture
def admin(app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    """A client that sends an admin's login."""
    asyncio.run(_ensure_default_tenant())
    with TestClient(create_app(app_settings), headers=_admin_headers(app_settings)) as client:
        yield client


def _young_recorded(ages: tuple[int, int] = (9, 17)) -> UUID:
    """A published recorded course for these ages, without lessons yet."""
    course_id = _recorded()

    async def make_young(s: Any) -> None:
        await s.execute(
            update(Course)
            .where(Course.id == course_id)
            .values(audience="young", price_egp_minor=90000, price_usd_minor=3000)
        )
        s.add(
            YoungProfile(
                tenant_id=DEFAULT_TENANT_ID,
                course_id=course_id,
                subject="programming",
                age_min=ages[0],
                age_max=ages[1],
            )
        )

    _db(make_young)
    return course_id


def _buy(client: TestClient, course_id: UUID, **body: Any) -> Any:
    """Order the recorded course."""
    return client.post(
        "/checkout",
        json={"terms": AGREED, "course_id": str(course_id), **body},
        headers={"Idempotency-Key": uuid4().hex},
    )


# --- The page ------------------------------------------------------------------------------------
def test_it_is_on_sale_once_it_has_a_lesson(admin: TestClient) -> None:
    course_id = _young_recorded()
    before = _listed(admin)[str(course_id)]
    assert before["kind"] == "recorded" and not before["available"]
    page = admin.get(f"/catalog/young-courses/{before['slug']}").json()
    assert page["lessons"] == [] and page["groups"] == []

    _lesson(course_id, _video(admin))
    page = admin.get(f"/catalog/young-courses/{before['slug']}").json()
    assert page["available"] and page["price"]["egp_minor"] == 90000
    [lesson] = page["lessons"]
    assert lesson["title_en"] == "One" and lesson["duration_seconds"] == 8.0
    # Nothing that opens the video.
    assert not [name for name in lesson if "id" in name]
    # The adults' catalog doesn't sell it.
    assert admin.get(f"/catalog/recorded-courses/{before['slug']}").status_code == 404


def test_a_recorded_course_has_no_group_to_wait_for(make_student: Any) -> None:  # noqa: F811
    someone = make_student()
    course_id = _young_recorded()
    assert someone.client.put(f"/me/courses/{course_id}/alert").status_code == 404


def test_without_a_price_it_waits(make_student: Any) -> None:  # noqa: F811
    buyer = make_student()
    child = _add(buyer, age=12)
    course_id = _young_recorded()
    _lesson(course_id, None)
    _db(lambda s: s.execute(update(Course).where(Course.id == course_id).values(price_usd_minor=0)))
    assert not _listed(buyer.client)[str(course_id)]["available"]
    assert _buy(buyer.client, course_id, student_id=child["id"]).status_code == 404


# --- Buying --------------------------------------------------------------------------------------
def test_a_guardian_buys_and_the_child_watches(make_student: Any) -> None:  # noqa: F811
    guardian, device = make_student(), make_student().client
    child = _add(guardian, age=12)
    course_id = _young_recorded((10, 14))
    # Not on sale without lessons, for anyone.
    assert guardian.client.get(f"/checkout/students?course_id={course_id}").status_code == 404
    assert _buy(guardian.client, course_id, student_id=child["id"]).status_code == 404

    _lesson(course_id, _video(guardian.client))
    options = guardian.client.get(f"/checkout/students?course_id={course_id}").json()
    assert options["young"] and options["me"]["problem"]
    assert [(c["id"], c["problem"]) for c in options["children"]] == [(child["id"], None)]
    bought = _buy(guardian.client, course_id, student_id=child["id"])
    assert bought.status_code == 201, bought.text
    assert bought.json()["amount_minor"] == 90000 and bought.json()["student_name"] == "Omar"
    assert bought.json()["item"]["young"]
    _pay(bought.json()["id"])
    owners = select(Enrollment.user_id).where(Enrollment.course_id == course_id)
    assert [str(u) for u in _db(lambda s: s.scalars(owners))] == [child["id"]]
    payer = select(Order.user_id).where(Order.id == UUID(bought.json()["id"]))
    assert str(_db(lambda s: s.scalar(payer))) != child["id"]

    # The course is in the child's account, not in the guardian's.
    _login(device, child["username"])
    course = device.get(f"/me/courses/{course_id}")
    assert course.status_code == 200 and len(course.json()["lessons"]) == 1
    assert guardian.client.get(f"/me/courses/{course_id}").status_code == 404
    options = guardian.client.get(f"/checkout/students?course_id={course_id}").json()
    assert options["children"][0]["problem"] == "enrolled"


def test_the_age_rules_are_the_same(make_student: Any) -> None:  # noqa: F811
    guardian = make_student()
    child = _add(guardian, age=10)
    course_id = _young_recorded((13, 15))
    _lesson(course_id, None)
    assert _reason(_buy(guardian.client, course_id, student_id=child["id"])) == "age"


def test_a_child_asks_for_a_recorded_course(make_student: Any) -> None:  # noqa: F811
    guardian, device = make_student(), make_student().client
    child = _add(guardian, age=12)
    course_id = _young_recorded()
    _lesson(course_id, None)
    slug = _db(lambda s: s.scalar(select(Course.slug).where(Course.id == course_id)))
    _login(device, child["username"])
    asked = device.post("/checkout/ask-guardian", json={"course_id": str(course_id)})
    assert asked.status_code == 202, asked.text
    [mail] = _jobs("send_guardian_request", "email", guardian.email)
    assert mail["item_type"] == "course"
    assert mail["link"].endswith(f"/checkout/course/{slug}?student={child['id']}")


def test_one_item_at_a_time(make_student: Any) -> None:  # noqa: F811
    client = make_student().client
    both = {"course_id": str(uuid4()), "cohort_id": str(uuid4())}
    assert client.get("/checkout/students").status_code == 400
    assert client.get("/checkout/students", params=both).status_code == 400
    assert client.post("/checkout/ask-guardian", json=both).status_code == 422
    assert client.post("/checkout/ask-guardian", json={}).status_code == 422


@pytest.mark.parametrize("locale", ["en", "ar"])
def test_the_email_has_no_group_for_a_recorded_course(locale: str) -> None:
    facts = {
        "name": "Mona",
        "student": "Omar",
        "course_title": "Python",
        "cohort_name": "",
        "cohort_starts": "",
        "contents": [],
        "link": "https://example.com/x",
    }
    # The first part is the subject.
    mail = render("guardian_request", locale, {**facts, "recorded": True})[1:]
    live = render("guardian_request", locale, {**facts, "recorded": False, "cohort_name": "G1"})[1:]
    word = "recorded" if locale == "en" else "مسجّلة"
    group = "Group" if locale == "en" else "المجموعة"
    assert all(word in part and group not in part for part in mail)
    assert all(word not in part and group in part for part in live)


@pytest.mark.parametrize("locale", ["en", "ar"])
def test_the_receipt_says_whose_account_has_the_course(locale: str) -> None:
    facts = {**CONTEXTS["payment_receipt"], "recorded": True, "student": "Omar"}
    opened = "account" if locale == "en" else "حساب"
    assert all(
        opened in part and "Omar" in part for part in render("payment_receipt", locale, facts)[1:]
    )


# --- From a live course --------------------------------------------------------------------------
def test_a_live_course_gets_a_recorded_version(admin: TestClient) -> None:
    live = _new(admin, price_egp_minor=250000)
    url = f"/admin/courses/{live['id']}"
    admin.put(f"{url}/young", json=PROFILE)
    admin.put(f"{url}/units", json=UNITS)
    _publish(admin, live)

    made = admin.post(f"{url}/recorded-copy")
    assert made.status_code == 201, made.text
    copy = made.json()
    assert (copy["kind"], copy["status"], copy["audience"]) == ("recorded", "draft", "young")
    assert copy["slug"] == f"{live['slug']}-recorded"
    assert copy["title_en"].endswith("(recorded)") and copy["price_egp_minor"] == 250000
    young = admin.get(f"/admin/courses/{copy['id']}/young").json()
    assert young == admin.get(f"{url}/young").json()
    # The live one is as it was, and the new one waits for the admin.
    assert live["id"] in _listed(admin) and copy["id"] not in _listed(admin)
    log = select(AuditEntry.after).where(AuditEntry.target_id == copy["id"])
    assert _db(lambda s: s.scalar(log))["copied_from"] == live["id"]

    # Once only, and not from a course that is recorded already.
    assert _reason(admin.post(f"{url}/recorded-copy")) == "copy_exists"
    again = admin.post(f"/admin/courses/{copy['id']}/recorded-copy")
    assert _reason(again) == "not_live"
    assert _publish(admin, copy).status_code == 200


def test_an_adults_course_stays_an_adults_course(admin: TestClient) -> None:
    live = _new(admin, slug=f"{uuid4().hex}-{'a' * 47}")
    copy = admin.post(f"/admin/courses/{live['id']}/recorded-copy").json()
    assert copy["audience"] == "adult" and len(copy["slug"]) <= 80


def test_only_admins_make_one(make_student: Any) -> None:  # noqa: F811
    assert make_student().client.post(f"/admin/courses/{uuid4()}/recorded-copy").status_code == 403
