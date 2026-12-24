"""Points and the weekly board (#377)."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.modules.cohorts import attendance
from edurima.modules.cohorts.models import CohortSession
from edurima.modules.family.service import CAIRO
from edurima.modules.points import service
from edurima.modules.points.models import PointEntry, PointProfile, PointSettings
from edurima.modules.points.privacy import erase_points, export_points
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, app_settings  # noqa: F401
from tests.modules.test_exercises import _join, _question, _write
from tests.modules.test_family import _add, _born, _login
from tests.modules.test_lessons import _course, _lesson
from tests.modules.test_waitlist import make_student
from tests.modules.test_young_places import _young_group

pytestmark = requires_db

__all__ = ["make_student"]


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    """An empty board, and the default values."""

    async def wipe(s: Any) -> None:
        for table in (PointEntry, PointProfile, PointSettings):
            await s.execute(delete(table))

    _db(wipe)
    yield
    _db(wipe)


@pytest.fixture
def admin(make_student: Any, app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    """An admin on the students' app."""
    app = make_student().client.app
    with TestClient(app, headers=_admin_headers(app_settings)) as client:
        yield client


def _young(make_student: Any, age: int = 16) -> tuple[TestClient, UUID]:
    """A student with their own account who told us their age."""
    client = make_student().client
    assert client.put("/me/birth-date", json={"birth_date": _born(age)}).status_code == 204
    return client, UUID(client.get("/me").json()["id"])


def _earn(user_id: UUID, points: int, days_ago: int = 0) -> None:
    """Points for something, as if earned some days ago."""

    async def add(s: Any) -> None:
        await service.get_or_make_profile(s, user_id)
        s.add(
            PointEntry(
                tenant_id=DEFAULT_TENANT_ID,
                user_id=user_id,
                kind="lesson",
                source_id=uuid4(),
                points=points,
                earned_at=datetime.now(UTC) - timedelta(days=days_ago),
            )
        )

    _db(add)


def test_the_week_starts_on_saturday_in_cairo() -> None:
    saturday = datetime(2026, 12, 19, tzinfo=CAIRO)
    for moment in (saturday, datetime(2026, 12, 24, 12, tzinfo=CAIRO)):
        assert service.week_start(moment) == saturday
    # Friday 23:59 is still the same week; back=-1 is the start of the next one.
    friday = datetime(2026, 12, 25, 23, 59, tzinfo=CAIRO)
    assert service.week_start(friday) == saturday
    assert service.week_start(friday, back=-1) == datetime(2026, 12, 26, tzinfo=CAIRO)
    assert service.week_start(friday, back=1) == datetime(2026, 12, 12, tzinfo=CAIRO)


def test_each_thing_counts_once_and_only_for_the_young(make_student: Any) -> None:
    client, user_id = _young(make_student)
    adult = UUID(make_student().client.get("/me").json()["id"])
    lesson = uuid4()

    async def twice(s: Any) -> list[int]:
        return [
            await service.award(s, user_id, "lesson", lesson),
            await service.award(s, user_id, "lesson", lesson),
            await service.award(s, user_id, "exercise", lesson, share=0.5),
            await service.award(s, adult, "lesson", lesson),
        ]

    assert _db(twice) == [5, 0, 5, 0]
    mine = client.get("/me/points").json()
    assert (mine["this_week"], mine["total"], mine["group"]) == (10, 10, "15-17")


def test_the_board_shows_nicknames_of_one_age_group(make_student: Any) -> None:
    client, user_id = _young(make_student, 16)
    _, friend = _young(make_student, 15)
    child = _add(make_student(), full_name="Omar Adel Hassan")
    _earn(user_id, 5)
    _earn(friend, 30)
    _earn(UUID(child["id"]), 99)

    response = client.get("/me/board")
    board = response.json()
    assert board["group"] == "15-17"
    assert [(r["place"], r["points"], r["me"]) for r in board["rows"]] == [
        (1, 30, False),
        (2, 5, True),
    ]
    # No names, and nothing that leads to an account.
    name = client.get("/me").json()["full_name"]
    for secret in ("Omar", name, str(friend), str(user_id)):
        assert secret not in response.text
    assert set(board["rows"][0]) == {"place", "nickname_en", "nickname_ar", "points", "me"}


def test_a_student_far_down_sees_their_place(make_student: Any) -> None:
    client, user_id = _young(make_student, 16)
    others = [_young(make_student, 16)[1] for _ in range(3)]
    for points, other in enumerate(others, start=10):
        _earn(other, points)
    _earn(user_id, 1)
    rows = _db(lambda s: service.board(s, (15, 17), also=user_id, size=2))
    assert [(r.place, r.points) for r in rows] == [(1, 12), (2, 11), (4, 1)]


def test_last_week_is_another_board(make_student: Any) -> None:
    client, user_id = _young(make_student)
    _earn(user_id, 7, days_ago=7)
    assert client.get("/me/board").json()["rows"] == []
    assert [r["points"] for r in client.get("/me/board?week=last").json()["rows"]] == [7]
    assert client.get("/me/points").json()["this_week"] == 0


def test_leaving_the_board(make_student: Any) -> None:
    client, user_id = _young(make_student)
    _earn(user_id, 7)
    left = client.put("/me/points", json={"on_board": False}).json()
    assert left["on_board"] is False and left["this_week"] == 7
    assert client.get("/me/board").json()["rows"] == []
    before = left["nickname_en"]
    back = client.put("/me/points", json={"on_board": True, "new_nickname": True}).json()
    assert back["nickname_en"] != before
    assert client.get("/me/board").json()["rows"][0]["nickname_en"] == back["nickname_en"]


def test_the_guardians_choice_goes_first(make_student: Any) -> None:
    guardian, stranger = make_student(), make_student()
    device = make_student().client
    child = _add(guardian)
    _login(device, child["username"])
    _earn(UUID(child["id"]), 7)
    url = f"/family/children/{child['id']}/points"
    assert stranger.client.get(url).status_code == 404
    assert stranger.client.put(url, json={"allowed": False}).status_code == 404

    stopped = guardian.client.put(url, json={"allowed": False}).json()
    assert stopped["guardian_allows"] is False and stopped["total"] == 7
    # The child can't undo it.
    mine = device.put("/me/points", json={"on_board": True}).json()
    assert mine["guardian_allows"] is False
    assert device.get("/me/board").json()["rows"] == []
    guardian.client.put(url, json={"allowed": True})
    assert len(device.get("/me/board").json()["rows"]) == 1

    # Without the agreement the account is stopped, so it leaves the board too.
    guardian.client.delete(f"/family/children/{child['id']}/consent")
    ages = service.group_of(13)
    assert ages is not None and _db(lambda s: service.board(s, ages)) == []


def test_adults_have_no_points_page(make_student: Any) -> None:
    client = make_student().client
    assert client.get("/me/points").status_code == 404
    assert client.get("/me/board").status_code == 404
    assert client.put("/me/points", json={"on_board": False}).status_code == 404


def test_an_admin_sets_values_and_sees_names(admin: TestClient, make_student: Any) -> None:
    client, user_id = _young(make_student)
    body = {"enabled": True, "lecture": 20, "lesson": 1, "exercise": 0}
    assert client.put("/admin/points/settings", json=body).status_code == 403
    assert admin.put("/admin/points/settings", json={**body, "lesson": 101}).status_code == 422
    assert admin.put("/admin/points/settings", json=body).json() == body
    assert admin.get("/admin/points/settings").json() == body
    earned = _db(lambda s: service.award(s, user_id, "lesson", uuid4()))
    assert earned == 1

    rows = admin.get("/admin/points/board?group=15-17").json()
    assert [r["name"] for r in rows] == [client.get("/me").json()["full_name"]]
    assert client.get("/admin/points/board?group=15-17").status_code == 403

    # Off: nothing is earned, and the pages are gone.
    admin.put("/admin/points/settings", json={**body, "enabled": False})
    assert _db(lambda s: service.award(s, user_id, "lecture", uuid4())) == 0
    assert client.get("/me/points").status_code == 404
    assert client.get("/me/board").status_code == 404


def test_solving_an_exercise_gives_points_once(admin: TestClient, make_student: Any) -> None:
    client, _ = _young(make_student)
    course_id = _course()
    _join(client, course_id=course_id)
    made = _write(admin, course_id, max_tries=2, questions=[_question(), _question()])
    first, second = made["questions"]
    right, wrong = (first["options"][0]["id"], first["options"][1]["id"])
    url = f"/exercises/{made['id']}/attempts"
    # Not the end yet: no points, so guessing isn't worth it.
    client.post(url, json={"answers": {first["id"]: [wrong]}})
    assert client.get("/me/points").json()["total"] == 0
    # One of two right at the end: half of 10.
    client.post(url, json={"answers": {first["id"]: [right], second["id"]: ["x"]}})
    assert client.get("/me/points").json()["total"] == 5


def test_finishing_a_lesson_gives_points_once(make_student: Any) -> None:
    client, _ = _young(make_student)
    course_id = _course()
    _join(client, course_id=course_id)
    lesson_id = _lesson(course_id, None)
    for done in (True, False, True):
        client.put(f"/lessons/{lesson_id}/progress", json={"completed": done})
    assert client.get("/me/points").json()["total"] == 5


def test_attending_half_a_lecture_gives_points(make_student: Any) -> None:
    _, user_id = _young(make_student)
    cohort_id = _young_group()
    query = select(CohortSession).where(CohortSession.cohort_id == cohort_id).limit(1)
    lecture = _db(lambda s: s.scalar(query))
    hour = update(CohortSession).where(CohortSession.id == lecture.id).values(duration_minutes=60)
    _db(lambda s: s.execute(hour))
    start = datetime.now(UTC) - timedelta(hours=2)

    def stay(begin: int, end: int | None) -> None:
        _db(
            lambda s: attendance.record_stay(
                s,
                room_name=lecture.room_name,
                user_id=user_id,
                joined_at=start + timedelta(minutes=begin),
                left_at=None if end is None else start + timedelta(minutes=end),
            )
        )

    def total() -> int:
        points: int = _db(lambda s: service.totals_of(s, user_id))[1]
        return points

    stay(0, 20)
    assert total() == 0
    # Back for the rest; the room closes without a leave event.
    stay(25, None)
    assert total() == 0
    closed = _db(
        lambda s: attendance.close_room(
            s, room_name=lecture.room_name, closed_at=start + timedelta(minutes=40)
        )
    )
    assert closed == 1 and total() == 10
    stay(41, 60)
    assert total() == 10


def test_export_and_erase(make_student: Any) -> None:
    _, user_id = _young(make_student)
    _earn(user_id, 7)
    exported = _db(lambda s: export_points(s, user_id))
    assert exported["nickname"] and [e["points"] for e in exported["entries"]] == [7]
    _db(lambda s: erase_points(s, user_id))
    assert _db(lambda s: export_points(s, user_id))["entries"] == []
