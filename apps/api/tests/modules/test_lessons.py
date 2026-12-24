"""Lessons of recorded courses (#14): who may stream, release dates, admin editing."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.ids import new_id
from edurima.core.storage import MemoryStorage
from edurima.modules.auth.models import User
from edurima.modules.catalog.models import Course
from edurima.modules.learning.models import Enrollment, Lesson
from edurima.modules.media.models import Video
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, app_settings, student  # noqa: F401

pytestmark = requires_db

PLAYLIST = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-TARGETDURATION:6
#EXT-X-KEY:METHOD=AES-128,URI="edurima:key"
#EXTINF:6.0,
seg_00000.ts
#EXTINF:2.0,
seg_00001.ts
#EXT-X-ENDLIST
"""


@pytest.fixture(autouse=True)
def _clean(student: TestClient) -> Iterator[None]:  # noqa: F811
    """Lessons block deleting videos, which other tests do."""
    yield
    _db(lambda s: s.execute(text("DELETE FROM lessons")))


def _add(*rows: Any) -> None:
    """Commit some rows."""

    async def add(s: Any) -> None:
        """Parents first, as listed."""
        for row in rows:
            s.add(row)
            await s.flush()

    _db(add)


def _course(kind: str = "recorded") -> UUID:
    """A published course."""
    course_id = new_id()
    _add(
        Course(
            id=course_id,
            tenant_id=DEFAULT_TENANT_ID,
            slug=f"rec-{uuid4().hex[:10]}",
            kind=kind,
            status="published",
            title_en="K8s",
            title_ar="K8s",
        )
    )
    return course_id


def _video(client: TestClient, status: str = "ready") -> UUID:
    """A finished video with one quality in the app's bucket."""
    video_id = new_id()
    prefix = f"tenants/t/videos/{video_id}/hls/run/"
    _add(
        Video(
            id=video_id,
            tenant_id=DEFAULT_TENANT_ID,
            title="Pods",
            status=status,
            source_key=f"{prefix}source.mp4",
            source_bytes=1,
            duration_seconds=8.0,
            output_prefix=prefix,
            renditions=[{"name": "720p", "width": 1280, "height": 720, "bandwidth": 4_000_000}],
            content_key=b"0123456789abcdef",
        )
    )
    storage = client.app.state.storage  # type: ignore[attr-defined]
    assert isinstance(storage, MemoryStorage)
    storage.put(f"{prefix}720p/index.m3u8", PLAYLIST.encode(), "application/vnd.apple.mpegurl")
    return video_id


def _lesson(course_id: UUID, video_id: UUID | None, **fields: Any) -> UUID:
    """The next lesson of a course."""
    lesson_id = new_id()
    row = {"position": 1, "title_en": "One", "title_ar": "One", **fields}
    _add(
        Lesson(
            id=lesson_id,
            tenant_id=DEFAULT_TENANT_ID,
            course_id=course_id,
            video_id=video_id,
            **row,
        )
    )
    return lesson_id


def _enroll(client: TestClient, course_id: UUID) -> None:
    """Give the logged-in student the course."""
    email = client.get("/me").json()["email"]
    user_id = _db(lambda s: s.scalar(select(User.id).where(User.email == email)))
    _add(Enrollment(tenant_id=DEFAULT_TENANT_ID, user_id=user_id, course_id=course_id))


# --- Streaming ------------------------------------------------------------------------------
def test_only_enrolled_students_get_the_stream(student: TestClient) -> None:  # noqa: F811
    course_id = _course()
    lesson_id = _lesson(course_id, _video(student))
    files = ("master.m3u8", "720p.m3u8", "key")
    urls = [f"/lessons/{lesson_id}/stream/{name}" for name in files]
    # Logged in but not enrolled: as if the lesson did not exist.
    assert [student.get(u).status_code for u in urls] == [404, 404, 404]
    with TestClient(student.app) as visitor:
        assert [visitor.get(u).status_code for u in urls] == [401, 401, 401]

    _enroll(student, course_id)
    master, quality, key = (student.get(u) for u in urls)
    assert "RESOLUTION=1280x720\n720p.m3u8" in master.text
    # Real addresses, signed for minutes; the key is a path next to the playlist.
    assert "stream" not in quality.text
    assert 'URI="key"' in quality.text
    assert quality.text.count("memory://get/") == 2
    assert "expires_in=300" in quality.text
    assert "#EXT-X-EDURIMA-RENEW:180\n#EXT-X-ENDLIST" in quality.text
    assert key.content == b"0123456789abcdef"
    # Nothing personal may stay in a cache.
    assert {r.headers["cache-control"] for r in (master, quality, key)} == {"private, no-store"}

    # A cancelled enrollment stops the next request.
    _db(
        lambda s: s.execute(
            update(Enrollment).where(Enrollment.course_id == course_id).values(status="refunded")
        )
    )
    assert [student.get(u).status_code for u in urls] == [404, 404, 404]


def test_a_lesson_opens_at_its_release_date(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    course_id = _course()
    soon = datetime.now(UTC) + timedelta(days=7)
    lesson_id = _lesson(course_id, _video(student), release_at=soon)
    _enroll(student, course_id)
    for name in ("master.m3u8", "720p.m3u8", "key"):
        locked = student.get(f"/lessons/{lesson_id}/stream/{name}")
        assert (locked.status_code, locked.json()["reason"]) == (403, "lesson_locked")
        assert datetime.fromisoformat(locked.json()["release_at"]) == soon
    # An admin checks lessons before they open.
    with TestClient(student.app, headers=_admin_headers(app_settings)) as admin:
        assert admin.get(f"/lessons/{lesson_id}/stream/key").status_code == 200
    past = datetime.now(UTC) - timedelta(seconds=1)
    _db(lambda s: s.execute(update(Lesson).values(release_at=past)))
    assert student.get(f"/lessons/{lesson_id}/stream/key").status_code == 200


@pytest.mark.parametrize("whole_course", [False, True])
def test_app_only_lessons_never_stream_to_the_web(
    student: TestClient,  # noqa: F811
    app_settings: Settings,  # noqa: F811
    whole_course: bool,
) -> None:
    """Chosen for the lesson or for its whole course (#170)."""
    course_id = _course()
    hidden = _lesson(course_id, _video(student), app_only=not whole_course)
    other = _lesson(course_id, _video(student), position=2)
    if whole_course:
        change = update(Course).where(Course.id == course_id).values(app_only=True)
        _db(lambda s: s.execute(change))
    _enroll(student, course_id)

    # The playlists and the key are refused, whatever the browser claims to be.
    for name in ("master.m3u8", "720p.m3u8", "key"):
        r = student.get(
            f"/lessons/{hidden}/stream/{name}", headers={"User-Agent": "EdurimaApp/1.0 iOS"}
        )
        assert (r.status_code, r.json()["reason"]) == (403, "app_only")
    assert student.get(f"/lessons/{other}/stream/key").status_code == (403 if whole_course else 200)

    # The page can say why, and "Continue" skips what can't play here.
    detail = student.get(f"/me/courses/{course_id}").json()
    assert [x["app_only"] for x in detail["lessons"]] == [True, whole_course]
    assert [x["playable"] for x in detail["lessons"]] == [False, not whole_course]
    assert detail["next_lesson_id"] == (None if whole_course else str(other))
    # Buyers see it before they pay, and the lesson's files stay on the web.
    slug = _db(lambda s: s.scalar(select(Course.slug).where(Course.id == course_id)))
    outline = student.get(f"/catalog/recorded-courses/{slug}").json()["lessons"]
    assert [x["app_only"] for x in outline] == [True, whole_course]
    assert student.get(f"/lessons/{hidden}/attachments").status_code == 200

    # Admins preview everything.
    admin_headers = _admin_headers(app_settings)
    with TestClient(student.app) as admin:
        r = admin.get(f"/lessons/{hidden}/stream/key", headers=admin_headers)
        assert r.status_code == 200


def test_unknown_qualities_and_unfinished_videos(student: TestClient) -> None:  # noqa: F811
    course_id = _course()
    ready = _lesson(course_id, _video(student))
    working = _lesson(course_id, _video(student, "processing"), position=2)
    empty = _lesson(course_id, None, position=3)
    _enroll(student, course_id)
    # The name becomes part of an object key, so only known ones pass.
    for name in ("1080p", "..%2F..%2Fsource", "720p%2F..%2F720p"):
        assert student.get(f"/lessons/{ready}/stream/{name}.m3u8").status_code == 404
    for lesson_id in (working, empty):
        assert student.get(f"/lessons/{lesson_id}/stream/master.m3u8").status_code == 404
        assert student.get(f"/lessons/{lesson_id}/stream/key").status_code == 404


# --- Admin -----------------------------------------------------------------------------------
@pytest.fixture
def admin(student: TestClient, app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    """An admin on the same app (and bucket) as the student."""
    with TestClient(student.app, headers=_admin_headers(app_settings)) as client:
        yield client


def test_an_admin_builds_a_course(admin: TestClient) -> None:
    course_id = _course()
    base = f"/admin/courses/{course_id}/lessons"
    video_id = str(_video(admin))
    for title in ("One", "Two", "Three"):
        body = {"title_en": title, "title_ar": title, "video_id": video_id}
        assert admin.post(base, json=body).status_code == 201
    rows = admin.get(base).json()
    assert [(r["position"], r["title_en"]) for r in rows] == [(1, "One"), (2, "Two"), (3, "Three")]
    assert (rows[0]["video_title"], rows[0]["video_status"]) == ("Pods", "ready")

    # Swap, rename, delete: the numbers stay 1, 2, 3.
    one, two, three = (r["id"] for r in rows)
    swapped = admin.put(f"{base}/order", json={"lesson_ids": [three, one, two]}).json()
    assert [r["title_en"] for r in swapped] == ["Three", "One", "Two"]
    renamed = admin.patch(f"/admin/lessons/{one}", json={"title_en": "Uno"}).json()
    assert renamed[1]["title_en"] == "Uno"
    assert renamed[1]["title_ar"] == "One"
    left = admin.delete(f"/admin/lessons/{three}").json()
    assert [(r["position"], r["title_en"]) for r in left] == [(1, "Uno"), (2, "Two")]
    # An order that misses a lesson came from an old page.
    assert admin.put(f"{base}/order", json={"lesson_ids": [one]}).status_code == 409


def test_weekly_release(admin: TestClient) -> None:
    course_id = _course()
    base = f"/admin/courses/{course_id}/lessons"
    for title in ("One", "Two", "Three"):
        admin.post(base, json={"title_en": title, "title_ar": title})
    start = "2027-02-01T18:00:00Z"
    rows = admin.put(f"{base}/release", json={"starts_at": start}).json()
    assert [r["release_at"][:10] for r in rows] == ["2027-02-01", "2027-02-08", "2027-02-15"]
    rows = admin.put(f"{base}/release", json={"starts_at": None}).json()
    assert [r["release_at"] for r in rows] == [None, None, None]


def test_wrong_courses_and_videos_are_refused(admin: TestClient) -> None:
    lesson = {"title_en": "x", "title_ar": "x"}
    live = admin.post(f"/admin/courses/{_course('live')}/lessons", json=lesson)
    assert (live.status_code, live.json()["reason"]) == (409, "not_recorded")
    base = f"/admin/courses/{_course()}/lessons"
    unknown = admin.post(base, json={**lesson, "video_id": str(uuid4())})
    assert (unknown.status_code, unknown.json()["reason"]) == (400, "unknown_video")


def test_a_video_in_use_stays(admin: TestClient) -> None:
    video_id = _video(admin)
    _lesson(_course(), video_id)
    refused = admin.delete(f"/admin/videos/{video_id}")
    assert (refused.status_code, refused.json()["reason"]) == (409, "video_in_use")
    assert admin.get(f"/admin/videos/{video_id}/stream/master.m3u8").status_code == 200
    assert admin.get(f"/admin/videos/{video_id}/stream/key").status_code == 200


def test_students_cannot_edit_or_preview(student: TestClient) -> None:  # noqa: F811
    course_id, video_id = _course(), _video(student)
    lesson_id = _lesson(course_id, video_id)
    refused = [
        student.get(f"/admin/courses/{course_id}/lessons"),
        student.post(
            f"/admin/courses/{course_id}/lessons", json={"title_en": "x", "title_ar": "x"}
        ),
        student.patch(f"/admin/lessons/{lesson_id}", json={}),
        student.delete(f"/admin/lessons/{lesson_id}"),
        student.put(f"/admin/courses/{course_id}/lessons/release", json={"starts_at": None}),
        student.get(f"/admin/videos/{video_id}/stream/key"),
        student.get(f"/admin/videos/{video_id}/stream/720p.m3u8"),
    ]
    assert {r.status_code for r in refused} == {403}
