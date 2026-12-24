"""Exercises with automatic marking (#376)."""

import asyncio
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.modules.cohorts.models import Cohort
from edurima.modules.exercises.marking import is_right
from edurima.modules.exercises.models import ExerciseAttempt, ExerciseQuestion
from edurima.modules.exercises.privacy import erase_attempts, export_attempts
from edurima.modules.learning.models import Enrollment
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, app_settings  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_lessons import _add, _course, _lesson
from tests.modules.test_waitlist import make_student

pytestmark = requires_db

__all__ = ["make_student"]

SECRET = "Because a list starts at zero."


# --- Marking ---------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("kind", "accepted", "answer", "right"),
    [
        ("one", ["a"], ["a"], True),
        ("one", ["a"], ["b"], False),
        ("one", ["a"], ["a", "b"], False),
        ("many", ["a", "b"], ["b", "a"], True),
        ("many", ["a", "b"], ["a"], False),
        ("many", ["a", "b"], ["a", "b", "b"], False),
        ("order", ["a", "b", "c"], ["a", "b", "c"], True),
        ("order", ["a", "b", "c"], ["b", "a", "c"], False),
        ("number", ["3.5"], ["3.5"], True),
        ("number", ["3.5"], ["٣٫٥"], True),
        ("number", ["3.5"], ["nan"], False),
        ("number", ["3.5"], ["3.6"], False),
        ("text", ["print", "print()"], [" PRINT "], True),
        ("text", ["for i"], ["for   i"], True),
        ("text", ["print"], ["input"], False),
        ("text", ["print"], [], False),
        ("text", ["print"], ["print", "input"], False),
    ],
)
def test_marking(kind: Any, accepted: list[str], answer: list[str], right: bool) -> None:
    question = ExerciseQuestion(kind=kind, accepted=accepted, tolerance=0)
    assert is_right(question, answer) is right


def test_a_number_may_be_close() -> None:
    question = ExerciseQuestion(kind="number", accepted=["0.3"], tolerance=0)
    assert is_right(question, [str(0.1 + 0.2)[:12]])
    question.tolerance = 0.05
    assert is_right(question, ["0.35"]) and not is_right(question, ["0.36"])


# --- Endpoints -------------------------------------------------------------------------------
@pytest.fixture
def admin(make_student: Any, app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    """An admin on the students' app."""
    app = make_student().client.app
    with TestClient(app, headers=_admin_headers(app_settings)) as client:
        yield client


def _question(**fields: Any) -> dict[str, Any]:
    """A choice question unless told otherwise."""
    return {
        "kind": "one",
        "prompt_en": "Which index is first?",
        "prompt_ar": "ما أول رقم؟",
        "options": [{"text_en": "0", "right": True}, {"text_en": "1"}],
        "explanation_en": SECRET,
        **fields,
    }


def _write(admin: TestClient, course_id: UUID, **fields: Any) -> dict[str, Any]:
    """A published exercise with one question."""
    body = {
        "title_en": "Lists",
        "title_ar": "القوائم",
        "published": True,
        "questions": [_question()],
        **fields,
    }
    response = admin.post(f"/admin/courses/{course_id}/exercises", json=body)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def _join(client: TestClient, **place: UUID) -> UUID:
    """Enroll the student in a course or a group."""
    user_id = UUID(client.get("/me").json()["id"])
    _add(Enrollment(tenant_id=DEFAULT_TENANT_ID, user_id=user_id, **place))
    return user_id


def _group(first_lecture_at: datetime) -> tuple[UUID, UUID]:
    """A live group with two weekly lectures: (course, cohort)."""
    _, cohort_id = asyncio.run(_make_cohort(first_lecture_at=first_lecture_at))
    query = select(Cohort.course_id).where(Cohort.id == cohort_id)
    return _db(lambda s: s.scalar(query)), cohort_id


def test_the_answer_stays_on_the_server_until_the_last_try(
    admin: TestClient, make_student: Any
) -> None:
    course_id = _course()
    student = make_student().client
    _join(student, course_id=course_id)
    made = _write(admin, course_id, max_tries=2)
    q = made["questions"][0]
    right, wrong = (o["id"] for o in q["options"])
    url = f"/exercises/{made['id']}"

    def send(option: str) -> Any:
        return student.post(f"{url}/attempts", json={"answers": {q["id"]: [option]}})

    # Before any answer, and after a wrong one with a try left: no hint anywhere.
    for response in (student.get(url), send(wrong)):
        item = response.json()["items"][0]
        assert item["accepted"] is None and item["explanation_en"] is None
        assert SECRET not in response.text and "tolerance" not in response.text
    assert item["right"] is False and item["answer"] == [wrong]

    # The last try opens the answer, and nothing more can be sent.
    last = send(right).json()
    assert last["solved"] and last["finished"] and last["best"] == 1
    assert last["items"][0]["accepted"] == [right] and last["items"][0]["explanation_en"] == SECRET
    refused = send(right)
    assert (refused.status_code, refused.json()["reason"]) == (409, "no_tries_left")


def test_a_full_mark_ends_it_early(admin: TestClient, make_student: Any) -> None:
    course_id = _course()
    student = make_student().client
    _join(student, course_id=course_id)
    made = _write(admin, course_id, max_tries=5)
    q = made["questions"][0]
    body = {"answers": {q["id"]: [q["options"][0]["id"]]}}
    done = student.post(f"/exercises/{made['id']}/attempts", json=body).json()
    assert done["finished"] and done["tries_used"] == 1
    listed = student.get("/me/exercises").json()
    assert [(e["id"], e["solved"], e["questions"]) for e in listed] == [(made["id"], True, 1)]


def test_only_students_of_the_course_and_only_published(
    admin: TestClient, make_student: Any
) -> None:
    course_id = _course()
    made = _write(admin, course_id)
    draft = _write(admin, course_id, published=False)
    outsider, student = make_student().client, make_student().client
    _join(student, course_id=course_id)
    assert outsider.get("/me/exercises").json() == []
    empty: dict[str, Any] = {"answers": {}}
    for client, exercise in ((outsider, made), (student, draft)):
        assert client.get(f"/exercises/{exercise['id']}").status_code == 404
        assert client.post(f"/exercises/{exercise['id']}/attempts", json=empty).status_code == 404
    # A cancelled place closes it again.
    _db(lambda s: s.execute(delete(Enrollment).where(Enrollment.course_id == course_id)))
    assert student.get(f"/exercises/{made['id']}").status_code == 404


def test_it_opens_with_its_lecture(admin: TestClient, make_student: Any) -> None:
    now = datetime.now(UTC)
    course_id, cohort_id = _group(now - timedelta(hours=1))
    student = make_student().client
    _join(student, cohort_id=cohort_id)
    first = _write(admin, course_id, after_lecture=1)
    second = _write(admin, course_id, after_lecture=2)
    third = _write(admin, course_id, after_lecture=3)
    listed = {e["id"]: e for e in student.get("/me/exercises").json()}
    assert listed[first["id"]]["open"] and student.get(f"/exercises/{first['id']}").is_success
    # Next week's is listed with its date, but can't be opened.
    closed = listed[second["id"]]
    assert not closed["open"]
    assert datetime.fromisoformat(closed["opens_at"]) > now
    assert listed[third["id"]]["opens_at"] is None
    refused = student.get(f"/exercises/{second['id']}")
    assert (refused.status_code, refused.json()["reason"]) == (409, "exercise_closed")


def test_it_opens_with_its_lesson(admin: TestClient, make_student: Any) -> None:
    course_id = _course()
    student = make_student().client
    _join(student, course_id=course_id)
    lesson_id = _lesson(course_id, None, release_at=datetime.now(UTC) + timedelta(days=1))
    made = _write(admin, course_id, lesson_id=str(lesson_id))
    assert not student.get("/me/exercises").json()[0]["open"]
    # A deleted lesson leaves the exercise with the course.
    _db(lambda s: s.execute(text("DELETE FROM lessons WHERE id = :id"), {"id": lesson_id}))
    assert student.get(f"/exercises/{made['id']}").json()["lesson_id"] is None


def test_lines_to_order_are_shown_mixed(admin: TestClient, make_student: Any) -> None:
    course_id = _course()
    student = make_student().client
    _join(student, course_id=course_id)
    lines = [{"text_en": line} for line in ("x = 1", "x = x + 1", "print(x)")]
    made = _write(admin, course_id, questions=[_question(kind="order", options=lines)])
    right = [o["id"] for o in made["questions"][0]["options"]]
    item = student.get(f"/exercises/{made['id']}").json()["items"][0]
    shown = [o["id"] for o in item["options"]]
    assert sorted(shown) == sorted(right) and shown != right
    done = student.post(
        f"/exercises/{made['id']}/attempts", json={"answers": {item["id"]: right}}
    ).json()
    assert done["solved"]


def test_answers_to_other_questions_are_refused(admin: TestClient, make_student: Any) -> None:
    course_id = _course()
    student = make_student().client
    _join(student, course_id=course_id)
    made = _write(admin, course_id)
    body = {"answers": {str(uuid4()): ["a"]}}
    assert student.post(f"/exercises/{made['id']}/attempts", json=body).status_code == 400


def test_an_admin_edits_and_reads_results(admin: TestClient, make_student: Any) -> None:
    course_id = _course()
    student = make_student().client
    user_id = _join(student, course_id=course_id)
    made = _write(admin, course_id)
    url = f"/admin/exercises/{made['id']}"
    q = made["questions"][0]
    student.post(f"/exercises/{made['id']}/attempts", json={"answers": {q["id"]: ["nope"]}})

    # The same question is kept (same id), a new one is added, titles change.
    changed = {**made, "title_en": "Lists again", "questions": [_question(kind="text"), q]}
    changed["questions"][0].update(options=[], accepted=["zero", " "])
    saved = admin.put(url, json=changed).json()
    assert saved["title_en"] == "Lists again" and saved["tried"] == 1 and saved["solved"] == 0
    assert [x["kind"] for x in saved["questions"]] == ["text", "one"]
    assert saved["questions"][1]["id"] == q["id"]
    assert saved["questions"][1]["options"] == q["options"]
    assert saved["questions"][0]["accepted"] == ["zero"]

    results = admin.get(f"{url}/results").json()
    assert [(s["user_id"], s["tries"], s["best"], s["solved"]) for s in results["students"]] == [
        (str(user_id), 1, 0, False)
    ]
    assert [x["right_first"] for x in results["questions"]] == [0, 0]
    # Tried: it can be hidden, not deleted.
    refused = admin.delete(url)
    assert (refused.status_code, refused.json()["reason"]) == (409, "exercise_tried")
    fresh = _write(admin, course_id)
    assert admin.delete(f"/admin/exercises/{fresh['id']}").status_code == 204
    assert [e["id"] for e in admin.get(f"/admin/courses/{course_id}/exercises").json()] == [
        made["id"]
    ]


@pytest.mark.parametrize(
    ("question", "reason"),
    [
        ({"options": [{"text_en": "0"}, {"text_en": "1"}]}, "no_right_answer"),
        ({"options": [{"text_en": "0", "right": True}]}, "too_few_options"),
        ({"kind": "number", "accepted": ["ten"]}, "not_a_number"),
        ({"kind": "text", "accepted": ["  "]}, "no_right_answer"),
    ],
)
def test_questions_without_a_clear_answer_are_refused(
    admin: TestClient, question: dict[str, Any], reason: str
) -> None:
    body = {"title_en": "A", "title_ar": "A", "questions": [_question(**question)]}
    refused = admin.post(f"/admin/courses/{_course()}/exercises", json=body)
    assert (refused.status_code, refused.json()["reason"]) == (400, reason)


def test_places_are_checked(admin: TestClient) -> None:
    course_id = _course()
    url = f"/admin/courses/{course_id}/exercises"
    body = {"title_en": "A", "title_ar": "A", "questions": [_question()]}
    other_lesson = str(_lesson(_course(), None))
    assert admin.post(url, json={**body, "lesson_id": other_lesson}).status_code == 404
    assert admin.post(url, json={**body, "after_lecture": 1}).json()["reason"] == "no_lectures"
    both = {**body, "after_lecture": 1, "lesson_id": other_lesson}
    assert admin.post(url, json=both).status_code == 422
    empty = admin.post(url, json={**body, "questions": [], "published": True})
    assert empty.json()["reason"] == "no_questions"


def test_students_cannot_write_or_read_results(admin: TestClient, make_student: Any) -> None:
    student = make_student().client
    course_id = _course()
    made = _write(admin, course_id)
    assert student.get(f"/admin/courses/{course_id}/exercises").status_code == 403
    assert student.get(f"/admin/exercises/{made['id']}/results").status_code == 403
    assert student.put(f"/admin/exercises/{made['id']}", json=made).status_code == 403
    assert student.delete(f"/admin/exercises/{made['id']}").status_code == 403


def test_export_and_erase(admin: TestClient, make_student: Any) -> None:
    course_id = _course()
    student = make_student().client
    user_id = _join(student, course_id=course_id)
    made = _write(admin, course_id)
    student.post(f"/exercises/{made['id']}/attempts", json={"answers": {}})
    exported = _db(lambda s: export_attempts(s, user_id))
    assert [(a["number"], a["right_count"], a["total"]) for a in exported] == [(1, 0, 1)]
    assert "accepted" not in json.dumps(exported)
    _db(lambda s: erase_attempts(s, user_id))
    left = _db(
        lambda s: s.scalar(select(ExerciseAttempt.id).where(ExerciseAttempt.user_id == user_id))
    )
    assert left is None
