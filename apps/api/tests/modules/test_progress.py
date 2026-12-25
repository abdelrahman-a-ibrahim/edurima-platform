"""A student's recorded courses, progress and attachments (#15)."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from edurima.core.config import Settings
from edurima.core.queue.models import Job
from edurima.core.storage import MemoryStorage
from edurima.modules.auth.models import User
from edurima.modules.learning.models import LessonProgress
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, app_settings, student  # noqa: F401
from tests.modules.test_lessons import (  # noqa: F401
    _clean,
    _course,
    _enroll,
    _lesson,
    _video,
    admin,
)

pytestmark = requires_db


def _course_with_lessons(client: TestClient) -> tuple[UUID, list[UUID]]:
    """Two playable lessons, one without a video, one that opens next week."""
    course_id = _course()
    later = datetime.now(UTC) + timedelta(days=7)
    ids = [
        _lesson(course_id, _video(client), position=1),
        _lesson(course_id, _video(client), position=2),
        _lesson(course_id, None, position=3),
        _lesson(course_id, _video(client), position=4, release_at=later),
    ]
    return course_id, ids


def test_progress_from_first_play_to_done(student: TestClient) -> None:  # noqa: F811
    course_id, (one, two, _, locked) = _course_with_lessons(student)
    assert student.get("/me/courses").json() == []
    assert student.get(f"/me/courses/{course_id}").status_code == 404
    _enroll(student, course_id)

    [card] = student.get("/me/courses").json()
    assert (card["percent"], card["lessons_total"], card["next_lesson_id"]) == (0, 4, str(one))
    shown = student.get(f"/me/courses/{course_id}").json()["lessons"]
    assert [(x["released"], x["playable"]) for x in shown] == [
        (True, True),
        (True, True),
        (True, False),
        (False, False),
    ]

    # The test video lasts 8 seconds: 5 is the middle, 7.5 is the end.
    def save(lesson_id: UUID, **body: Any) -> Any:
        """Send progress as the player does."""
        return student.put(f"/lessons/{lesson_id}/progress", json=body).json()

    assert save(one, position_seconds=5) == {"position_seconds": 5, "completed": False}
    assert save(one, position_seconds=8) == {"position_seconds": 8, "completed": True}
    # Watching again from the start doesn't undo it; the button does.
    assert save(one, position_seconds=1) == {"position_seconds": 1, "completed": True}
    [card] = student.get("/me/courses").json()
    assert (card["percent"], card["next_lesson_id"]) == (25, str(two))
    assert save(one, completed=False) == {"position_seconds": 1, "completed": False}
    assert save(two, completed=True)["completed"]
    # A position past the end is cut to the length of the video.
    assert save(two, position_seconds=5000)["position_seconds"] == 8

    # Locked lessons take no progress.
    refused = student.put(f"/lessons/{locked}/progress", json={"completed": True})
    assert refused.status_code == 403


def test_progress_is_exported_and_erased(student: TestClient) -> None:  # noqa: F811
    course_id, (one, *_) = _course_with_lessons(student)
    _enroll(student, course_id)
    student.put(f"/lessons/{one}/progress", json={"position_seconds": 3})
    [row] = student.get("/me/export").json()["lesson_progress"]
    assert (row["lesson_id"], row["position_seconds"]) == (str(one), 3)
    email = student.get("/me").json()["email"]
    user_id = _db(lambda s: s.scalar(select(User.id).where(User.email == email)))

    from edurima.modules.learning.privacy import erase_progress

    _db(lambda s: erase_progress(s, user_id))
    left = select(func.count(LessonProgress.id)).where(LessonProgress.user_id == user_id)
    assert _db(lambda s: s.scalar(left)) == 0


# --- Attachments ------------------------------------------------------------------------------
@pytest.fixture
def lesson(admin: TestClient) -> Iterator[tuple[UUID, UUID]]:  # noqa: F811
    """A course with one lesson."""
    course_id = _course()
    yield course_id, _lesson(course_id, _video(admin))


def _attach(client: TestClient, lesson_id: UUID, name: str) -> Any:
    """Upload and attach a file as the admin page does."""
    ticket = client.post(
        f"/admin/lessons/{lesson_id}/attachments/upload", json={"name": name, "size": 4}
    ).json()
    storage = client.app.state.storage  # type: ignore[attr-defined]
    assert isinstance(storage, MemoryStorage)
    storage.put(ticket["key"], b"data", ticket["headers"]["Content-Type"])
    return client.post(
        f"/admin/lessons/{lesson_id}/attachments", json={"name": name, "key": ticket["key"]}
    )


def test_only_enrolled_students_download(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    course_id = _course()
    lesson_id = _lesson(course_id, _video(student))
    # One client for both roles: two would share database connections across event loops.
    own, as_admin = dict(student.headers), _admin_headers(app_settings)
    student.headers.update(as_admin)
    [file] = _attach(student, lesson_id, "شرائح.pdf").json()
    student.headers = own  # type: ignore[assignment]
    urls = (f"/lessons/{lesson_id}/attachments", f"/attachments/{file['id']}/download")
    assert [student.get(u).status_code for u in urls] == [404, 404]
    _enroll(student, course_id)
    assert student.get(urls[0]).json() == [{"id": file["id"], "name": "شرائح.pdf", "bytes": 4}]
    # Signed for minutes, and saved under its own name.
    link = student.get(urls[1]).json()["url"]
    assert "expires_in=300" in link
    assert "filename=" in link

    # Students can't add or remove files.
    assert student.delete(f"/admin/attachments/{file['id']}").status_code == 403
    removed = student.delete(f"/admin/attachments/{file['id']}", headers=as_admin)
    assert removed.json() == []
    assert student.get(urls[1]).status_code == 404


def test_wrong_files_are_refused(
    admin: TestClient,  # noqa: F811
    lesson: tuple[UUID, UUID],
) -> None:
    _, lesson_id = lesson
    base = f"/admin/lessons/{lesson_id}/attachments"
    for name, size, code in (
        ("page.html", 4, 400),
        ("big.pdf", 10**10, 400),
        ("../x.pdf", 4, 422),
        ("a\nb.pdf", 4, 422),
    ):
        answer = admin.post(f"{base}/upload", json={"name": name, "size": size})
        assert answer.status_code == code, name
    # A key of another folder, and one that was never uploaded.
    folder = f"tenants/{uuid4()}/lessons/{lesson_id}/x"
    assert admin.post(base, json={"name": "a.pdf", "key": folder}).status_code == 400
    ticket = admin.post(f"{base}/upload", json={"name": "a.pdf", "size": 4}).json()
    unfinished = admin.post(base, json={"name": "a.pdf", "key": ticket["key"]})
    assert unfinished.status_code == 400


def test_deleting_a_lesson_deletes_its_files(
    admin: TestClient,  # noqa: F811
    lesson: tuple[UUID, UUID],
) -> None:
    _, lesson_id = lesson
    _attach(admin, lesson_id, "a.pdf")
    assert admin.delete(f"/admin/lessons/{lesson_id}").json() == []
    prefixes = _db(
        lambda s: s.scalars(select(Job.payload["prefix"].astext).where(Job.status == "queued"))
    )
    assert any(str(lesson_id) in (prefix or "") for prefix in prefixes)
