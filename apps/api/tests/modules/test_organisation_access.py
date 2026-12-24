"""What an agreement opens to a class (#383): courses, files, exercises and private groups."""

from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import DEFAULT_TENANT_ID
from edurima.core.queue.models import Job
from edurima.modules.billing.items import Line, owned_courses, plan
from edurima.modules.cohorts.handlers import send_session_reminders
from edurima.modules.learning.models import LessonAttachment
from edurima.modules.learning.service import grant_course_access
from edurima.modules.organisations.dates import today
from edurima.modules.organisations.models import Agreement
from tests.conftest import requires_db
from tests.modules.test_billing import _buy, _db, app_settings  # noqa: F401
from tests.modules.test_exercises import _write
from tests.modules.test_lessons import _add, _course, _lesson, _video
from tests.modules.test_organisation_people import School, join, reason, school  # noqa: F401
from tests.modules.test_organisations import (
    admin,  # noqa: F401
    new_agreement,
)
from tests.modules.test_waitlist import make_student

pytestmark = requires_db

__all__ = ["make_student"]


def enter(school: School, new_person: Any, role: str = "student") -> Any:  # noqa: F811
    """Somebody who joined the class by email."""
    person = new_person()
    response = school.invite(
        school.manager.client, role, person.email, class_id=str(school.class_id)
    )
    assert response.status_code == 204, response.text
    assert join(person).status_code == 204
    return person


@pytest.fixture
def university(admin: TestClient, make_student: Any) -> School:  # noqa: F811
    """An organisation whose students are adults, with a recorded course."""
    return School(admin, make_student, org_type="university")


def move(school: School, **fields: Any) -> None:  # noqa: F811
    """Change the agreement in the database."""
    query = update(Agreement).where(Agreement.id == UUID(school.agreement["id"])).values(**fields)
    _db(lambda s: s.execute(query))


def lesson_with_file(school: School) -> tuple[UUID, UUID]:  # noqa: F811
    """A lesson with a video and a file: (lesson, file)."""
    lesson_id = _lesson(school.course_id, _video(school.admin))
    file = LessonAttachment(
        tenant_id=DEFAULT_TENANT_ID,
        lesson_id=lesson_id,
        name="notes.pdf",
        key="tenants/t/attachments/notes.pdf",
        bytes=4,
    )
    _add(file)
    return lesson_id, file.id


# --- Courses, lessons and files -----------------------------------------------------------------
def test_everything_opens_and_closes_with_the_agreement(
    university: School,
    make_student: Any,  # noqa: F811
) -> None:
    lesson_id, file_id = lesson_with_file(university)
    exercise = _write(university.admin, university.course_id)
    student = enter(university, make_student)
    course_id = str(university.course_id)
    urls = (
        f"/me/courses/{course_id}",
        f"/lessons/{lesson_id}/stream/key",
        f"/lessons/{lesson_id}/stream/720p.m3u8",
        f"/lessons/{lesson_id}/attachments",
        f"/attachments/{file_id}/download",
        f"/exercises/{exercise['id']}",
    )

    def codes(person: Any) -> set[int]:
        """What the person gets from every address."""
        # Every test client has its own storage; the video is in the admin's.
        person.client.app.state.storage = university.admin.app.state.storage  # type: ignore[attr-defined]
        found = {person.client.get(url).status_code for url in urls}
        progress = {"position_seconds": 1}
        found.add(person.client.put(f"/lessons/{lesson_id}/progress", json=progress).status_code)
        listed = person.client.get("/me/courses").json()
        # The lists and the pages always say the same.
        assert (course_id in {c["id"] for c in listed}) == (found == {200})
        return found

    # Students, teachers and managers get in; anybody else gets a 404.
    teacher = enter(university, make_student, "teacher")
    for person in (student, teacher, university.manager):
        assert codes(person) == {200}
    assert codes(make_student()) == {404}

    # The last day counts; the day after, everything is closed.
    move(university, ends_on=today())
    assert codes(student) == {200}
    move(university, starts_on=today() - timedelta(days=9), ends_on=today() - timedelta(days=1))
    for person in (student, teacher, university.manager):
        assert codes(person) == {404}

    # It works again when the agreement is made longer, with the progress kept.
    move(university, ends_on=today() + timedelta(days=9))
    assert codes(student) == {200}
    lesson = student.client.get(f"/me/courses/{course_id}").json()["lessons"][0]
    assert lesson["position_seconds"] == 1

    # Not yet started, stopped by us, or archived.
    move(university, starts_on=today() + timedelta(days=1))
    assert codes(student) == {404}
    move(university, starts_on=today())
    url = f"/admin/agreements/{university.agreement['id']}/end"
    assert university.admin.post(url).status_code == 200
    assert codes(student) == {404}


def test_leaving_the_class_or_losing_the_course_closes_it(
    university: School,
    make_student: Any,  # noqa: F811
) -> None:
    _lesson(university.course_id, None)
    student = enter(university, make_student)
    url = f"/me/courses/{university.course_id}"
    manager = university.manager.client
    assert student.client.get(url).status_code == 200

    # The class stops studying the course.
    body = {"name": "7A", "course_ids": []}
    assert manager.put(f"/classes/{university.class_id}", json=body).status_code == 200
    assert student.client.get(url).status_code == 404
    body["course_ids"] = [str(university.course_id)]  # type: ignore[assignment]
    assert manager.put(f"/classes/{university.class_id}", json=body).status_code == 200
    assert student.client.get(url).status_code == 200

    # The student leaves the class.
    people = manager.get(f"/classes/{university.class_id}").json()["people"]
    [member] = [p["member_id"] for p in people if p["role"] == "student"]
    url_member = f"/classes/{university.class_id}/members/{member}"
    assert manager.delete(url_member).status_code == 204
    assert student.client.get(url).status_code == 404


def test_what_a_school_lends_is_not_owned(university: School, make_student: Any) -> None:  # noqa: F811
    _lesson(university.course_id, None)
    student = enter(university, make_student)
    user_id = UUID(student.client.get("/me").json()["id"])
    course_id = university.course_id

    # The student can still buy it, and then it stays after the agreement.
    assert _db(lambda s: owned_courses(s, user_id)) == set()
    assert _db(lambda s: plan(s, "course", course_id, user_id, set())) == [
        Line("course", course_id)
    ]
    assert _db(
        lambda s: grant_course_access(
            s, user_id=user_id, course_id=course_id, source="paid", order_id=None
        )
    )
    move(university, status="ended")
    assert student.client.get(f"/me/courses/{course_id}").status_code == 200
    # Listed once while both ways are open.
    move(university, status="active")
    assert len(student.client.get("/me/courses").json()) == 1


# --- Live courses -------------------------------------------------------------------------------
class Live:
    """A university class that studies a live course, with a private group ready for it."""

    def __init__(self, staff: TestClient, new_person: Any) -> None:
        self.school = School(staff, new_person, org_type="university")
        self.course_id = _course("live")
        agreement = new_agreement(staff, self.school.id, self.course_id, seats=5)
        self.school.agreement = agreement
        self.school.course_id = self.course_id
        self.school.class_id = self.school.new_class("Live", agreement["id"])
        self.cohort_id = self.new_group()

    def new_group(
        self, status: str = "private", course_id: UUID | None = None, first: int = -5
    ) -> str:
        """A group with a lecture ``first`` hours from now (it is over) and one tomorrow."""
        staff, now = self.school.admin, datetime.now(UTC)
        body = {
            "course_id": str(course_id or self.course_id),
            "slug": f"private-{uuid4().hex[:8]}",
            "name_en": "Nile group",
            "name_ar": "مجموعة النيل",
            "starts_on": today().isoformat(),
            "seat_limit": 30,
        }
        created = staff.post("/admin/cohorts", json=body)
        assert created.status_code == 201, created.text
        cohort_id: str = created.json()["id"]
        for number, hours in ((1, first), (2, 20)):
            lecture = {
                "title_en": f"Lecture {number}",
                "title_ar": f"محاضرة {number}",
                "starts_at": (now + timedelta(hours=hours)).isoformat(),
            }
            r = staff.post(f"/admin/cohorts/{cohort_id}/sessions", json=lecture)
            assert r.status_code == 201, r.text
        if status != "draft":
            r = staff.patch(f"/admin/cohorts/{cohort_id}", json={"status": status})
            assert r.status_code == 200, r.text
        return cohort_id

    def link(self, cohort_id: str | None, client: TestClient | None = None) -> Any:
        """Let the class study in this group."""
        return (client or self.school.admin).put(
            f"/admin/classes/{self.school.class_id}/courses/{self.course_id}/group",
            json={"cohort_id": cohort_id},
        )


@pytest.fixture
def live(admin: TestClient, make_student: Any) -> Live:  # noqa: F811
    """A class with a live course."""
    return Live(admin, make_student)


def test_a_class_studies_in_its_private_group(live: Live, make_student: Any) -> None:  # noqa: F811
    student = enter(live.school, make_student)
    exercises = [_write(live.school.admin, live.course_id, after_lecture=n) for n in (1, 2)]

    def open_now() -> list[bool]:
        """Which exercises the student may do."""
        listed = {e["id"]: e["open"] for e in student.client.get("/me/exercises").json()}
        return [listed[e["id"]] for e in exercises]

    # Without our lectures, the school's teacher decides when to do which exercise.
    assert student.client.get("/me/cohorts").json() == []
    assert open_now() == [True, True]
    # A live course has no page of lessons.
    assert student.client.get("/me/courses").json() == []
    assert student.client.get(f"/me/courses/{live.course_id}").status_code == 404

    assert live.link(live.cohort_id).status_code == 204
    [group] = student.client.get("/me/cohorts").json()
    assert group["id"] == live.cohort_id and len(group["sessions"]) == 2
    # The lecture before the group was linked is not an absence; its exercise is open.
    assert open_now() == [True, False]
    ics = f"/me/cohorts/{live.cohort_id}/calendar.ics"
    assert student.client.get(ics).status_code == 200
    assert make_student().client.get(ics).status_code == 404

    # Our admins see who is in the group, and the reminder goes to them.
    rows = live.school.admin.get(f"/admin/cohorts/{live.cohort_id}/enrollments").json()
    assert [(r["email"], r["source"]) for r in rows] == [(student.email, "organisation")]
    _db(send_session_reminders)
    waiting = select(Job.id).where(Job.payload["email"].astext == student.email)
    assert (
        _db(lambda s: s.scalar(waiting.where(Job.kind == "notifications.send_session_reminder")))
        is not None
    )

    # The end of the agreement closes the group too.
    move(live.school, status="ended")
    assert student.client.get("/me/cohorts").json() == []
    assert student.client.get(ics).status_code == 404
    assert student.client.get("/me/exercises").json() == []


def test_only_a_private_group_of_the_course_is_linked(live: Live) -> None:
    assert reason(live.link(live.new_group("draft"))) == "wrong_group"
    assert reason(live.link(live.new_group(course_id=_course("live")))) == "wrong_group"
    assert live.link(str(uuid4())).status_code == 404
    # Managers can't choose groups: they are our lectures.
    assert live.link(live.cohort_id, live.school.manager.client).status_code == 403
    # A course the class doesn't study.
    url = f"/admin/classes/{live.school.class_id}/courses/{uuid4()}/group"
    assert live.school.admin.put(url, json={"cohort_id": None}).status_code == 404

    # The page shows the group, and it can be taken away.
    page = f"/classes/{live.school.class_id}"
    assert live.link(live.cohort_id).status_code == 204
    assert live.school.manager.client.get(page).json()["groups"][0]["cohort_id"] == live.cohort_id
    assert live.link(None).status_code == 204
    assert live.school.manager.client.get(page).json()["groups"] == []


def test_a_private_group_is_never_on_sale(live: Live, make_student: Any) -> None:  # noqa: F811
    staff, url = live.school.admin, f"/admin/cohorts/{live.cohort_id}"
    slug = staff.get(url).json()["slug"]
    visitor = make_student().client
    assert visitor.get(f"/cohorts/{slug}").status_code == 404
    assert _buy(visitor, UUID(live.new_group(first=9))).json()["code"] == "sold_out"
    # Neither can it be put on sale later, or teach something else.
    for change in ({"status": "open"}, {"status": "running"}, {"status": "draft"}):
        assert reason(staff.patch(url, json=change)) == "private_group"
    assert reason(staff.patch(url, json={"course_id": str(_course("live"))})) == "private_group"
    # An open group has paying students, so it doesn't become private.
    price = {"price_egp_minor": 1000, "status": "open"}
    other = f"/admin/cohorts/{live.new_group('draft')}"
    assert staff.patch(other, json=price).status_code == 200
    assert reason(staff.patch(other, json={"status": "private"})) == "private_group"
    # Its lectures are cancelled, not deleted: students may be waiting for them.
    lecture = staff.get(url).json()["sessions"][1]["id"]
    assert reason(staff.delete(f"/admin/sessions/{lecture}")) == "has_students"
    # It ends like any other group.
    assert staff.patch(url, json={"status": "completed"}).status_code == 200


# --- The first page -----------------------------------------------------------------------------
def test_my_classes(live: Live, make_student: Any) -> None:  # noqa: F811
    student = enter(live.school, make_student)
    assert live.link(live.cohort_id).status_code == 204
    [mine] = student.client.get("/me/classes").json()
    assert mine["name"] == "Live" and mine["open"]
    assert [c["cohort_id"] for c in mine["courses"]] == [live.cohort_id]
    # Before the first day the student sees when it opens, and nothing is open.
    move(live.school, starts_on=today() + timedelta(days=3))
    [mine] = student.client.get("/me/classes").json()
    assert not mine["open"]
    assert date.fromisoformat(mine["starts_on"]) == today() + timedelta(days=3)
    assert student.client.get("/me/cohorts").json() == []
    move(live.school, status="ended")
    assert student.client.get("/me/classes").json() == []
