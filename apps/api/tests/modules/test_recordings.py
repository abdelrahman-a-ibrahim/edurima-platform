"""Private lecture recordings (#163): admin upload, enrolled-only short-lived playback URLs."""

import asyncio
import os
import socket
from datetime import datetime
from urllib.parse import parse_qs, urlparse
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient

from edurima.adapters.s3 import S3Storage
from edurima.core.config import Settings
from edurima.core.storage import MemoryStorage, ObjectInfo
from edurima.main import create_app
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _student
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_live_sessions import _enroll, _first_session_id


@pytest.fixture
def app_settings(settings: Settings) -> Settings:
    return settings.model_copy(
        update={"cookie_secure": False, "hibp_enabled": False, "redis_url": None}
    )


def _storage(client: TestClient) -> MemoryStorage:
    """The in-memory bucket behind a test app."""
    storage = client.app.state.storage  # type: ignore[attr-defined]
    assert isinstance(storage, MemoryStorage)
    return storage


def _upload(admin: TestClient, headers: dict[str, str], session_id: UUID, **info: object) -> str:
    """Presign an upload and pretend the browser finished it; returns the key."""
    r = admin.post(f"/admin/sessions/{session_id}/recording/upload", headers=headers)
    assert r.status_code == 200, r.text
    ticket = r.json()
    assert ticket["headers"] == {"Content-Type": "video/mp4"}
    object_info = {"size": 1024, "content_type": "video/mp4", **info}
    _storage(admin).objects[ticket["key"]] = ObjectInfo(**object_info)  # type: ignore[arg-type]
    return str(ticket["key"])


@requires_db
def test_admin_attaches_and_enrolled_student_streams(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    headers = _admin_headers(app_settings)
    with TestClient(create_app(app_settings)) as admin:
        key = _upload(admin, headers, session_id)
        assert key.startswith(f"tenants/{app_settings.default_tenant_id}/recordings/{session_id}/")
        r = admin.put(f"/admin/sessions/{session_id}/recording", json={"key": key}, headers=headers)
        assert r.status_code == 200, r.text
        lecture = next(s for s in r.json()["sessions"] if s["id"] == str(session_id))
        assert lecture["has_recording"] is True

        # The student app shares nothing with the admin app but the database.
        student = _student(app_settings)
        _enroll(student, cohort_id)
        schedule = student.get("/me/cohorts").json()[0]["sessions"]
        assert next(s for s in schedule if s["id"] == str(session_id))["has_recording"] is True

        r = student.get(f"/sessions/{session_id}/recording")
        assert r.status_code == 200, r.text
        body = r.json()
        # Short-lived (minutes, not the video length) and renewed before expiry.
        assert parse_qs(urlparse(body["url"]).query)["expires_in"] == ["300"]
        expires = datetime.fromisoformat(body["expires_at"])
        renew = datetime.fromisoformat(body["renew_after"])
        assert renew < expires
        # Every call issues a fresh URL: replays are unlimited while enrolled.
        assert student.get(f"/sessions/{session_id}/recording").status_code == 200

        # An app-only course hides its recordings from the web (#170); admins still preview.
        course_id = admin.get(f"/admin/cohorts/{cohort_id}", headers=headers).json()["course_id"]
        change = {"app_only": True, "summary_en": "K8s", "summary_ar": "K8s"}
        r = admin.patch(f"/admin/courses/{course_id}", json=change, headers=headers)
        assert r.json()["app_only"] is True
        assert student.get("/me/cohorts").json()[0]["app_only"] is True
        r = student.get(f"/sessions/{session_id}/recording")
        assert (r.status_code, r.json()["reason"]) == (403, "app_only")
        assert admin.get(f"/sessions/{session_id}/recording", headers=headers).status_code == 200


@requires_db
def test_not_enrolled_or_no_recording_is_404(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    headers = _admin_headers(app_settings)
    student = _student(app_settings)
    _enroll(student, cohort_id)
    # Enrolled, but nothing uploaded yet.
    assert student.get(f"/sessions/{session_id}/recording").status_code == 404
    with TestClient(create_app(app_settings)) as admin:
        key = _upload(admin, headers, session_id)
        admin.put(f"/admin/sessions/{session_id}/recording", json={"key": key}, headers=headers)
    outsider = _student(app_settings)
    assert outsider.get(f"/sessions/{session_id}/recording").status_code == 404
    # Students can't use the admin endpoints.
    assert student.post(f"/admin/sessions/{session_id}/recording/upload").status_code == 403


@requires_db
def test_upload_checks(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    headers = _admin_headers(app_settings)
    with TestClient(create_app(app_settings)) as admin:
        attach = lambda k: admin.put(  # noqa: E731
            f"/admin/sessions/{session_id}/recording", json={"key": k}, headers=headers
        )
        # A key from another lecture or tenant is refused.
        assert attach(f"tenants/x/recordings/{session_id}/a.mp4").status_code == 400
        # Confirmed before the upload finished.
        ticket = admin.post(f"/admin/sessions/{session_id}/recording/upload", headers=headers)
        assert attach(ticket.json()["key"]).status_code == 400
        # Not MP4, or too large: refused and the file is deleted.
        bad_type = _upload(admin, headers, session_id, content_type="video/x-matroska")
        assert attach(bad_type).status_code == 400
        too_big = _upload(admin, headers, session_id, size=app_settings.recording_max_bytes + 1)
        assert attach(too_big).status_code == 400
        assert bad_type not in _storage(admin).objects
        assert too_big not in _storage(admin).objects


@requires_db
def test_replace_and_remove_delete_old_files(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    headers = _admin_headers(app_settings)
    with TestClient(create_app(app_settings)) as admin:
        url = f"/admin/sessions/{session_id}/recording"
        first = _upload(admin, headers, session_id)
        admin.put(url, json={"key": first}, headers=headers)
        second = _upload(admin, headers, session_id)
        assert admin.put(url, json={"key": second}, headers=headers).status_code == 200
        assert first not in _storage(admin).objects
        r = admin.delete(url, headers=headers)
        assert r.status_code == 200
        assert second not in _storage(admin).objects
        lecture = next(s for s in r.json()["sessions"] if s["id"] == str(session_id))
        assert lecture["has_recording"] is False


def test_s3_presigned_urls_are_signed_and_short_lived(settings: Settings) -> None:
    """Presigning is offline: no bucket needed."""
    storage = S3Storage(settings.model_copy(update={"storage_backend": "s3"}))
    get_query = parse_qs(urlparse(storage.presign_get("k/a.mp4", expires_in=300)).query)
    assert get_query["X-Amz-Expires"] == ["300"]
    assert "X-Amz-Signature" in get_query
    put_query = parse_qs(
        urlparse(storage.presign_put("k/a.mp4", content_type="video/mp4", expires_in=60)).query
    )
    # The content type is signed, so the browser can't upload another type.
    assert "content-type" in put_query["X-Amz-SignedHeaders"][0]


def test_s3_urls_use_the_public_endpoint(settings: Settings) -> None:
    """The API may call storage internally while browsers use a public host."""
    storage = S3Storage(
        settings.model_copy(
            update={
                "storage_backend": "s3",
                "s3_endpoint_url": "http://minio:9000",
                "s3_public_endpoint_url": "http://localhost:9000",
            }
        )
    )
    assert urlparse(storage.presign_get("k/a.mp4", expires_in=60)).netloc == "localhost:9000"


def _minio_up(url: str) -> bool:
    parsed = urlparse(url)
    try:
        socket.create_connection((parsed.hostname, parsed.port or 80), timeout=0.5).close()
        return True
    except OSError:
        return False


@pytest.mark.skipif(
    not os.environ.get("S3_TEST_ENDPOINT") or not _minio_up(os.environ["S3_TEST_ENDPOINT"]),
    reason="set S3_TEST_ENDPOINT to a running MinIO (make dev) to run this test",
)
def test_round_trip_against_minio(settings: Settings) -> None:
    """Upload with a presigned PUT, read it back, and see an expired URL refused."""
    s3 = settings.model_copy(
        update={"storage_backend": "s3", "s3_endpoint_url": os.environ["S3_TEST_ENDPOINT"]}
    )
    storage = S3Storage(s3)
    key = "tests/round-trip.mp4"
    put = storage.presign_put(key, content_type="video/mp4", expires_in=60)
    assert httpx.put(put, content=b"fake", headers={"Content-Type": "video/mp4"}).is_success
    # The signed content type must match exactly.
    wrong = httpx.put(put, content=b"x", headers={"Content-Type": "text/html"})
    assert wrong.status_code == 403
    assert asyncio.run(storage.head(key)) == ObjectInfo(size=4, content_type="video/mp4")
    assert httpx.get(storage.presign_get(key, expires_in=60)).content == b"fake"
    # An expired URL (copied out of the player earlier) stops working.
    expired = storage.presign_get(key, expires_in=1)
    asyncio.run(asyncio.sleep(2))
    assert httpx.get(expired).status_code == 403
    asyncio.run(storage.delete(key))
    assert asyncio.run(storage.head(key)) is None
