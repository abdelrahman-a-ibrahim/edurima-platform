"""What students think of a lecture (#437): who answers, when, and who sees what."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.modules.auth.models import User
from edurima.modules.auth.service import erase_account
from edurima.modules.cohorts.models import CohortSession, SessionAttendance, SessionFeedback
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, _student, app_settings  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_live_sessions import (
    _assign,
    _enroll,
    _first_session_id,
    _make_instructor,
)

pytestmark = requires_db


@pytest.fixture
def cohort_id() -> UUID:
    """A new group."""
    return asyncio.run(_make_cohort())[1]


@pytest.fixture
def lecture(cohort_id: UUID) -> UUID:
    """Its first lecture, over since an hour ago."""
    session_id = _first_session_id(cohort_id)
    _ended(session_id, timedelta(hours=1))
    return session_id


@pytest.fixture
def teacher(app_settings: Settings, cohort_id: UUID) -> tuple[TestClient, dict[str, str]]:  # noqa: F811
    """The group's instructor: a client and its headers."""
    client = _student(app_settings)
    user_id, headers = _make_instructor(app_settings, client)
    _assign(cohort_id, user_id)
    return client, headers


def _ended(session_id: UUID, ago: timedelta) -> None:
    """End a lecture of two hours this long ago."""
    end = datetime.now(UTC) - ago
    values = {"status": "ended", "ended_at": end, "starts_at": end - timedelta(hours=2)}
    query = update(CohortSession).where(CohortSession.id == session_id).values(**values)
    _db(lambda s: s.execute(query))


def _was_there(client: TestClient, cohort_id: UUID, session_id: UUID, *, stays: int = 1) -> UUID:
    """Enroll the student and put them in the room; twice after a reconnect."""
    user_id = _enroll(client, cohort_id)
    _in_room(user_id, session_id, stays)
    return user_id


def _in_room(user_id: UUID, session_id: UUID, stays: int = 1) -> None:
    """Stays in the lecture's room."""

    async def add(s: Any) -> None:
        for i in range(stays):
            joined = datetime.now(UTC) - timedelta(hours=2, minutes=i)
            s.add(
                SessionAttendance(
                    tenant_id=DEFAULT_TENANT_ID,
                    session_id=session_id,
                    user_id=user_id,
                    joined_at=joined,
                    left_at=joined + timedelta(seconds=30),
                )
            )

    _db(add)


def _rate(client: TestClient, session_id: UUID, rating: int, comment: str = "", **kw: Any) -> Any:
    """Send an answer."""
    body = {"rating": rating, "comment": comment}
    return client.put(f"/sessions/{session_id}/feedback", json=body, **kw)


def _mine(client: TestClient, session_id: UUID) -> Any:
    """What the dashboard says about the lecture."""
    [group] = client.get("/me/cohorts").json()
    return next(s["feedback"] for s in group["sessions"] if s["id"] == str(session_id))


def test_a_student_who_was_there_answers_and_changes_it(
    app_settings: Settings,  # noqa: F811
    cohort_id: UUID,
    lecture: UUID,
) -> None:
    student = _student(app_settings)
    _was_there(student, cohort_id, lecture, stays=2)
    asked = _mine(student, lecture)
    assert (asked["open"], asked["rating"], asked["comment"]) == (True, None, "")
    assert _rate(student, lecture, 2, " Too fast ").json()["comment"] == "Too fast"
    # The second answer replaces the first.
    assert _rate(student, lecture, 4).status_code == 200
    assert _mine(student, lecture) == {**asked, "rating": 4}
    count = select(func.count()).where(SessionFeedback.session_id == lecture)
    assert _db(lambda s: s.scalar(count)) == 1
    for bad in (0, 6):
        assert _rate(student, lecture, bad).status_code == 422
    assert _rate(student, lecture, 3, "x" * 1001).status_code == 422


def test_only_after_the_lecture_and_for_a_week(
    app_settings: Settings,  # noqa: F811
    cohort_id: UUID,
    lecture: UUID,
) -> None:
    answered, silent = _student(app_settings), _student(app_settings)
    for client in (answered, silent):
        _was_there(client, cohort_id, lecture)
    assert _rate(answered, lecture, 5).status_code == 200
    _ended(lecture, timedelta(days=7, minutes=1))
    late = _rate(silent, lecture, 1)
    assert (late.status_code, late.json()["reason"]) == (409, "feedback_closed")
    # Their answer stays on the page; who said nothing isn't asked any more.
    assert _mine(answered, lecture)["open"] is False and _mine(answered, lecture)["rating"] == 5
    assert _mine(silent, lecture) is None

    now = {"status": "live", "ended_at": None, "starts_at": datetime.now(UTC)}
    query = update(CohortSession).where(CohortSession.id == lecture).values(**now)
    _db(lambda s: s.execute(query))
    early = _rate(silent, lecture, 1)
    assert (early.status_code, early.json()["reason"]) == (409, "feedback_early")


def test_who_cannot_answer(
    app_settings: Settings,  # noqa: F811
    cohort_id: UUID,
    lecture: UUID,
    teacher: tuple[TestClient, dict[str, str]],
) -> None:
    # In the group, but not in the lecture.
    absent, outsider = _student(app_settings), _student(app_settings)
    _enroll(absent, cohort_id)
    refused = _rate(absent, lecture, 5)
    assert (refused.status_code, refused.json()["reason"]) == (403, "not_attended")
    assert _mine(absent, lecture) is None
    assert _rate(outsider, lecture, 5).status_code == 404
    # The instructor was in the room, but not as a student.
    client, headers = teacher
    _in_room(UUID(client.get("/me").json()["id"]), lecture)
    assert _rate(client, lecture, 5, headers=headers).json()["reason"] == "not_attended"
    [group] = client.get("/me/cohorts", headers=headers).json()
    assert all(s["feedback"] is None for s in group["sessions"])


def test_the_instructor_sees_no_names_and_nothing_before_three_answers(
    app_settings: Settings,  # noqa: F811
    cohort_id: UUID,
    lecture: UUID,
    teacher: tuple[TestClient, dict[str, str]],
) -> None:
    client, headers = teacher
    url = f"/cohorts/{cohort_id}/feedback"
    students = [_student(app_settings) for _ in range(3)]
    ids = [_was_there(s, cohort_id, lecture) for s in students]
    _rate(students[0], lecture, 1, "No sound")
    _rate(students[1], lecture, 5)
    closed = {"session_id": str(lecture), "answers": 2, "needed": 3}
    assert client.get(url, headers=headers).json() == [{**closed, "average": None, "comments": []}]

    _rate(students[2], lecture, 5, "<b>Great</b>")
    [row] = client.get(url, headers=headers).json()
    assert (row["answers"], row["average"]) == (3, 3.7)
    assert sorted(row["comments"]) == ["<b>Great</b>", "No sound"]
    assert set(row) == {"session_id", "answers", "needed", "average", "comments"}

    # Names are for admins; students and other instructors see nothing.
    by_name = f"/admin/sessions/{lecture}/feedback"
    rows = client.get(by_name, headers=_admin_headers(app_settings)).json()
    assert [(r["user_id"], r["rating"]) for r in rows][0] == (str(ids[0]), 1)
    assert all(r["name"] for r in rows)
    assert client.get(by_name, headers=headers).status_code == 403
    assert students[0].get(url).status_code == 403
    other = _student(app_settings)
    _, other_headers = _make_instructor(app_settings, other)
    assert other.get(url, headers=other_headers).status_code == 404

    # A deleted account takes its answer along, and then there are too few again.
    export = students[0].get("/me/export").json()["lecture_feedback"]
    assert [(x["rating"], x["comment"]) for x in export] == [(1, "No sound")]

    async def erase(s: Any) -> None:
        await erase_account(s, await s.get(User, ids[0]))

    _db(erase)
    [row] = client.get(url, headers=headers).json()
    assert (row["answers"], row["average"], row["comments"]) == (2, None, [])
