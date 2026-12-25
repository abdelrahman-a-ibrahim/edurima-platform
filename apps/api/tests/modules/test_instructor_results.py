"""An instructor sees the exercise results of their own groups, and nothing else (#405)."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.modules.auth.models import User
from edurima.modules.auth.tokens import issue_access_token
from edurima.modules.catalog.models import Course
from edurima.modules.cohorts.models import CohortInstructor
from edurima.modules.learning.models import Enrollment
from tests.conftest import requires_db
from tests.modules.test_billing import _db, app_settings
from tests.modules.test_exercises import _group, _join, _question, _write, admin
from tests.modules.test_lessons import _add
from tests.modules.test_waitlist import make_student

pytestmark = requires_db

__all__ = ["admin", "app_settings", "make_student"]  # fixtures, re-used


@pytest.fixture
def teach(make_student: Any, app_settings: Settings) -> Iterator[Any]:  # noqa: F811
    """Factory: an instructor assigned to these groups."""
    clients: list[TestClient] = []

    def make(*cohorts: UUID) -> TestClient:
        account = make_student()
        user_id = UUID(account.client.get("/me").json()["id"])
        _db(lambda s: s.execute(update(User).where(User.id == user_id).values(role="instructor")))
        _add(
            *(
                CohortInstructor(tenant_id=DEFAULT_TENANT_ID, cohort_id=c, user_id=user_id)
                for c in cohorts
            )
        )
        token = issue_access_token(
            app_settings,
            user_id=user_id,
            tenant_id=DEFAULT_TENANT_ID,
            role="instructor",
            session_id=uuid4(),
            mfa=True,
        )
        client = TestClient(account.client.app, headers={"Authorization": f"Bearer {token}"})
        clients.append(client.__enter__())
        return client

    yield make
    for client in clients:
        client.__exit__(None, None, None)


def _answer(client: TestClient, exercise: dict[str, Any], *, right: bool) -> None:
    """One try at an exercise with one question."""
    [q] = exercise["questions"]
    option = q["options"][0 if right else 1]["id"]
    sent = client.post(
        f"/exercises/{exercise['id']}/attempts", json={"answers": {q["id"]: [option]}}
    )
    assert sent.status_code in (200, 201), sent.text


def test_the_page_of_a_group(admin: TestClient, make_student: Any, teach: Any) -> None:  # noqa: F811
    course_id, cohort_id = _group(datetime.now(UTC) - timedelta(days=1))
    exercise = _write(admin, course_id, max_tries=3)
    _write(admin, course_id, published=False, title_en="Draft")
    good, slow = make_student().client, make_student().client
    ids = [str(_join(c, cohort_id=cohort_id)) for c in (good, slow)]
    teacher = teach(cohort_id)

    [card] = teacher.get("/instructor/groups").json()
    assert (card["id"], card["students"], card["exercises"]) == (str(cohort_id), 2, 1)

    _answer(good, exercise, right=False)
    _answer(good, exercise, right=True)
    page = teacher.get(f"/instructor/groups/{cohort_id}").json()
    [row] = page["exercise_rows"]
    assert (row["id"], row["tried"], row["solved"]) == (exercise["id"], 1, 1)
    numbers = {s["user_id"]: (s["tried"], s["solved"]) for s in page["student_rows"]}
    assert numbers == {ids[0]: (1, 1), ids[1]: (0, 0)}

    one = teacher.get(f"/instructor/groups/{cohort_id}/exercises/{exercise['id']}").json()
    [student] = one["students"]
    assert (student["user_id"], student["tries"], student["solved"]) == (ids[0], 2, True)
    assert len(one["waiting"]) == 1
    # Wrong at the first try: that is what makes a question hard.
    assert [q["right_first"] for q in one["questions"]] == [0]


def test_another_group_of_the_same_course_stays_closed(
    admin: TestClient,  # noqa: F811
    make_student: Any,  # noqa: F811
    teach: Any,
) -> None:
    course_id, mine = _group(datetime.now(UTC) - timedelta(days=1))
    other_course, theirs = _group(datetime.now(UTC) - timedelta(days=1))
    exercise, foreign = _write(admin, course_id), _write(admin, other_course)
    # The same student group on the other side has results too.
    stranger = make_student().client
    _join(stranger, cohort_id=theirs)
    _join(stranger, course_id=course_id)
    _answer(stranger, exercise, right=True)
    teacher = teach(mine)

    assert [g["id"] for g in teacher.get("/instructor/groups").json()] == [str(mine)]
    assert teacher.get(f"/instructor/groups/{theirs}").status_code == 404
    assert teacher.get(f"/instructor/groups/{uuid4()}").status_code == 404
    url = f"/instructor/groups/{mine}/exercises"
    # An exercise of another course, through my own group.
    assert teacher.get(f"{url}/{foreign['id']}").status_code == 404
    # Someone with the course but not in my group doesn't show.
    page = teacher.get(f"{url}/{exercise['id']}").json()
    assert page["students"] == [] and page["waiting"] == []
    assert teacher.get(f"/instructor/groups/{mine}").json()["exercise_rows"][0]["tried"] == 0


def test_who_gets_nothing(admin: TestClient, make_student: Any, teach: Any) -> None:  # noqa: F811
    course_id, cohort_id = _group(datetime.now(UTC) - timedelta(days=1))
    exercise = _write(admin, course_id)
    student, teacher = make_student().client, teach(cohort_id)
    _join(student, cohort_id=cohort_id)
    urls = [
        f"/instructor/groups/{cohort_id}",
        f"/instructor/groups/{cohort_id}/exercises/{exercise['id']}",
    ]
    assert student.get("/instructor/groups").json() == []
    assert [student.get(u).status_code for u in urls] == [404, 404]
    assert [teacher.get(u).status_code for u in urls] == [200, 200]
    assert [admin.get(u).status_code for u in urls] == [200, 200]
    # Taken off the group: closed at once.
    _db(
        lambda s: s.execute(delete(CohortInstructor).where(CohortInstructor.cohort_id == cohort_id))
    )
    assert [teacher.get(u).status_code for u in urls] == [404, 404]


def test_people_who_left_and_young_names(admin: TestClient, make_student: Any, teach: Any) -> None:  # noqa: F811
    course_id, cohort_id = _group(datetime.now(UTC) - timedelta(days=1))
    exercise = _write(admin, course_id, questions=[_question()])
    stays, left = make_student().client, make_student().client
    stay_id, left_id = (_join(c, cohort_id=cohort_id) for c in (stays, left))
    for client in (stays, left):
        _answer(client, exercise, right=True)

    async def change(s: Any) -> None:
        await s.execute(
            update(Enrollment).where(Enrollment.user_id == left_id).values(status="cancelled")
        )
        await s.execute(update(User).where(User.id == stay_id).values(full_name="Mona Adel Hassan"))
        await s.execute(update(Course).where(Course.id == course_id).values(audience="young"))

    _db(change)
    page = teach(cohort_id).get(f"/instructor/groups/{cohort_id}").json()
    assert [s["name"] for s in page["student_rows"]] == ["Mona H."]
    assert page["exercise_rows"][0]["tried"] == 1
    assert _db(lambda s: s.scalar(select(User.email).where(User.id == stay_id))) not in str(page)
