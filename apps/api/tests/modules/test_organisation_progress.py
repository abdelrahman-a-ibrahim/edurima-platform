"""The school's dashboard (#384): the numbers, who sees which class, and the CSV file."""

import csv
import io
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, update
from sqlalchemy.engine import Engine

from edurima.modules.cohorts.models import CohortSession
from tests.conftest import requires_db
from tests.modules.test_billing import _db, app_settings  # noqa: F401
from tests.modules.test_exercises import _join, _question, _write
from tests.modules.test_lessons import _course, _lesson
from tests.modules.test_organisation_access import Live, enter, live, move, university
from tests.modules.test_organisation_people import School
from tests.modules.test_organisations import admin
from tests.modules.test_reports import _attend
from tests.modules.test_waitlist import make_student

pytestmark = requires_db

__all__ = ["admin", "live", "make_student", "university"]


def watch(person: Any, lesson_id: UUID) -> None:
    """Complete a lesson."""
    r = person.client.put(f"/lessons/{lesson_id}/progress", json={"completed": True})
    assert r.status_code == 200, r.text


def answer(person: Any, exercise: dict[str, Any], *right: bool) -> None:
    """One try; each value says whether to answer that question right."""
    page = person.client.get(f"/exercises/{exercise['id']}").json()
    answers = {}
    for question, good in zip(page["items"], right, strict=True):
        wanted = "0" if good else "1"
        [option] = [o["id"] for o in question["options"] if o["text_en"] == wanted]
        answers[question["id"]] = [option]
    r = person.client.post(f"/exercises/{exercise['id']}/attempts", json={"answers": answers})
    assert r.status_code < 300, r.text


def progress(person: Any, class_id: str) -> dict[str, Any]:
    """The page of a class."""
    r = person.client.get(f"/classes/{class_id}/progress")
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def test_the_numbers_of_a_class(university: School, make_student: Any) -> None:  # noqa: F811
    lessons = [_lesson(university.course_id, None, position=n) for n in (1, 2)]
    questions = [_question(), _question()]
    exercises = [
        _write(university.admin, university.course_id, questions=questions) for _ in range(2)
    ]
    _write(university.admin, university.course_id, published=False)
    busy, quiet = (enter(university, make_student) for _ in range(2))

    # One lesson of two; one exercise of two, half right at first and then all right.
    watch(busy, lessons[0])
    answer(busy, exercises[0], True, False)
    answer(busy, exercises[0], True, True)

    # What they learn on their own is not the school's business.
    own_course = _course()
    own_lesson = _lesson(own_course, None)
    _join(busy.client, course_id=own_course)
    watch(busy, own_lesson)

    page = progress(university.manager, university.class_id)
    [course] = page["courses"]
    assert (course["lessons"], course["exercises"]) == (2, 2)
    by_activity = sorted(page["students"], key=lambda s: s["last_active"] is None)
    [numbers] = by_activity[0]["courses"]
    assert numbers["lessons_done"] == 1 and numbers["exercises_done"] == 1
    assert (numbers["right"], numbers["asked"]) == (2, 2)
    assert by_activity[0]["results"] == [
        {"exercise_id": exercises[0]["id"], "right": 2, "total": 2, "tries": 2}
    ]
    assert by_activity[1]["last_active"] is None and by_activity[1]["results"] == []
    # Two students, so everything counts half as much.
    assert page["summary"] == {
        "class_id": university.class_id,
        "students": 2,
        "active": 1,
        "lessons": 25,
        "exercises": 25,
        "score": 100,
        "attendance": None,
    }
    assert [(e["done_by"], e["score"]) for e in page["exercises"]] == [(1, 100), (0, None)]
    assert quiet.email not in str(page)


def test_attendance_of_our_lectures(live: Live, make_student: Any) -> None:  # noqa: F811
    here, away = (enter(live.school, make_student) for _ in range(2))
    assert live.link(live.cohort_id).status_code == 204
    # A lecture that began ten minutes ago has just ended.
    now = datetime.now(UTC)
    first = (
        update(CohortSession)
        .where(CohortSession.cohort_id == UUID(live.cohort_id), CohortSession.position == 1)
        .values(starts_at=now - timedelta(minutes=10), status="ended", ended_at=now)
        .returning(CohortSession.id)
    )
    lecture_id = _db(lambda s: s.scalar(first))
    user_id = UUID(here.client.get("/me").json()["id"])
    _attend(lecture_id, user_id, now - timedelta(minutes=9), 8)

    page = progress(live.school.manager, live.school.class_id)
    assert sorted((n["attended"], n["held"]) for s in page["students"] for n in s["courses"]) == [
        (0, 1),
        (1, 1),
    ]
    assert page["summary"]["attendance"] == 50
    # The report still works when the agreement is over.
    move(live.school, status="ended")
    page = progress(live.school.manager, live.school.class_id)
    assert page["state"] == "ended" and page["summary"]["attendance"] == 50
    assert away.email not in str(page)


def test_who_sees_which_class(university: School, make_student: Any) -> None:  # noqa: F811
    teacher = enter(university, make_student, "teacher")
    student = enter(university, make_student)
    other = university.new_class("8B")
    overview = f"/organisations/{university.id}/progress"

    def seen(person: Any) -> set[str]:
        """The classes in the overview; the file has to agree."""
        found = {c["class_id"] for c in person.client.get(overview).json()}
        assert person.client.get(f"{overview}.csv").status_code == 200
        return found

    assert seen(university.manager) == {university.class_id, other}
    assert seen(teacher) == {university.class_id}
    assert university.admin.get(overview).status_code == 200

    # Another school's manager, a student, and a teacher of another class.
    stranger = School(university.admin, make_student).manager
    urls = [f"/classes/{university.class_id}/progress", overview]
    for person in (student, stranger, make_student()):
        for url in urls:
            assert person.client.get(url).status_code == 404
            assert person.client.get(f"{url}.csv").status_code == 404
    assert teacher.client.get(f"/classes/{other}/progress").status_code == 404
    assert teacher.client.get(f"/classes/{other}/progress.csv").status_code == 404


def test_the_file(university: School, make_student: Any) -> None:  # noqa: F811
    _lesson(university.course_id, None)
    enter(university, make_student)
    # A class name that a spreadsheet would run.
    body = {"name": "=1+1", "course_ids": [str(university.course_id)]}
    manager: TestClient = university.manager.client
    assert manager.put(f"/classes/{university.class_id}", json=body).status_code == 200
    r = manager.get(f"/classes/{university.class_id}/progress.csv", params={"locale": "en"})
    assert r.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert rows[0][:3] == ["Class", "Student", "Course"] and len(rows) == 2
    assert rows[1][0] == "'=1+1"
    assert rows[1][3:] == ["0", "1", "0", "0", "", "0", "0", ""]
    arabic = manager.get(f"/classes/{university.class_id}/progress.csv").content
    assert "الفصل" in arabic.decode("utf-8-sig")


def test_more_students_need_no_more_queries(university: School, make_student: Any) -> None:  # noqa: F811
    _write(university.admin, university.course_id)
    counted: list[str] = []

    def count(*args: Any) -> None:
        """Remember every statement."""
        counted.append(args[2])

    def queries() -> int:
        """How many statements the page takes."""
        counted.clear()
        event.listen(Engine, "before_cursor_execute", count)
        try:
            progress(university.manager, university.class_id)
        finally:
            event.remove(Engine, "before_cursor_execute", count)
        return len(counted)

    enter(university, make_student)
    one = queries()
    for _ in range(3):
        enter(university, make_student)
    assert one > 5 and queries() == one


@pytest.mark.parametrize(("part", "whole", "share"), [(1, 3, 33), (3, 2, 100), (0, 0, None)])
def test_percent(part: int, whole: int, share: int | None) -> None:
    from edurima.modules.organisations.progress import percent

    assert percent(part, whole) == share
