"""Files of live lectures (#424): who uploads, who downloads, and what is refused."""

import asyncio
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from edurima.core.config import Settings
from edurima.core.queue.models import Job
from edurima.core.storage import MemoryStorage, ObjectInfo
from edurima.main import create_app
from edurima.modules.admin.models import AuditEntry
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, _student
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_live_sessions import (
    _assign,
    _enroll,
    _first_session_id,
    _make_instructor,
)

pytestmark = requires_db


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


def _add(
    client: TestClient, session_id: UUID, name: str = "slides.pdf", **kw: Any
) -> tuple[str, list[dict[str, Any]]]:
    """Sign, pretend the browser uploaded, attach; returns the key and the lecture's files."""
    base = f"/sessions/{session_id}/files"
    r = client.post(f"{base}/upload", json={"name": name, "size": 5}, **kw)
    assert r.status_code == 200, r.text
    ticket = r.json()
    _storage(client).objects[ticket["key"]] = ObjectInfo(
        size=5, content_type="application/octet-stream"
    )
    r = client.post(base, json={"name": name, "key": ticket["key"]}, **kw)
    assert r.status_code == 201, r.text
    return ticket["key"], r.json()


def test_an_instructor_adds_and_a_student_downloads(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    teacher = _student(app_settings)
    teacher_id, headers = _make_instructor(app_settings, teacher)
    _assign(cohort_id, teacher_id)
    key, files = _add(teacher, session_id, headers=headers)
    [file] = files
    assert (file["name"], file["bytes"]) == ("slides.pdf", 5)

    # The student sees it with the lecture, before it starts, and gets a short-lived address.
    student = _student(app_settings)
    _enroll(student, cohort_id)
    first, second = student.get("/me/cohorts").json()[0]["sessions"]
    assert first["files"] == files and second["files"] == []
    assert student.get(f"/sessions/{session_id}/files").json() == files
    url = student.get(f"/session-files/{file['id']}/download").json()["url"]
    assert key in url and "expires_in=300" in url
    # Reading only: students add and remove nothing.
    body = {"name": "x.pdf", "size": 5}
    assert student.post(f"/sessions/{session_id}/files/upload", json=body).status_code == 403
    assert (
        student.post(
            f"/sessions/{session_id}/files", json={"name": "x.pdf", "key": key}
        ).status_code
        == 403
    )
    assert student.delete(f"/session-files/{file['id']}").status_code == 403

    # Removing it deletes the object; both steps are in the audit log.
    assert teacher.delete(f"/session-files/{file['id']}", headers=headers).json() == []
    assert key not in _storage(teacher).objects

    async def actions(s: Any) -> list[str]:
        rows = await s.scalars(
            select(AuditEntry.action)
            .where(AuditEntry.target_id == str(session_id))
            .order_by(AuditEntry.id)
        )
        return list(rows)

    assert _db(actions) == ["session.attach", "session.detach"]


def test_outsiders_get_404(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    admin = {"headers": _admin_headers(app_settings)}
    outsider = _student(app_settings)
    # Someone who teaches another group is an outsider here too.
    other = _student(app_settings)
    other_id, headers = _make_instructor(app_settings, other)
    _assign(asyncio.run(_make_cohort())[1], other_id)
    with TestClient(create_app(app_settings)) as client:
        _, [file] = _add(client, session_id, **admin)
        for who, kw in ((outsider, {}), (other, {"headers": headers})):
            assert who.get(f"/sessions/{session_id}/files", **kw).status_code == 404
            assert who.get(f"/session-files/{file['id']}/download", **kw).status_code == 404
        # Another group's instructor can't add or remove files either.
        body = {"name": "x.pdf", "size": 5}
        base = f"/sessions/{session_id}/files"
        assert other.post(f"{base}/upload", json=body, headers=headers).status_code == 404
        assert (
            other.post(base, json={"name": "x.pdf", "key": "k"}, headers=headers).status_code == 404
        )
        assert other.delete(f"/session-files/{file['id']}", headers=headers).status_code == 404
        # Unknown ids look the same.
        assert outsider.get(f"/session-files/{uuid4()}/download").status_code == 404
        assert client.get(base).status_code == 401


def test_what_an_upload_refuses(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    base = f"/sessions/{session_id}/files"
    kw = {"headers": _admin_headers(app_settings)}
    with TestClient(create_app(app_settings)) as client:

        def sign(name: str, size: int = 5) -> Any:
            """Ask for an upload address."""
            return client.post(f"{base}/upload", json={"name": name, "size": size}, **kw)

        assert sign("setup.exe").json()["reason"] == "attachment_type"
        too_big = app_settings.attachment_max_bytes + 1
        assert sign("big.zip", too_big).json()["reason"] == "attachment_size"
        assert sign("../etc/passwd.txt").status_code == 422
        # A key of another folder, and an upload that never finished.
        for key in ("tenants/x/lectures/y/z", sign("a.pdf").json()["key"]):
            r = client.post(base, json={"name": "a.pdf", "key": key}, **kw)
            assert r.status_code == 400, key
        # At most 20 files.
        for i in range(20):
            _add(client, session_id, f"f{i}.pdf", **kw)
        key = sign("last.pdf").json()["key"]
        r = client.post(base, json={"name": "last.pdf", "key": key}, **kw)
        assert (r.status_code, r.json()["reason"]) == (409, "too_many_attachments")


def test_deleting_a_lecture_deletes_its_files(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort(cohort_status="draft"))
    session_id = _first_session_id(cohort_id)
    kw = {"headers": _admin_headers(app_settings)}
    with TestClient(create_app(app_settings)) as client:
        key, _ = _add(client, session_id, **kw)
        assert client.delete(f"/admin/sessions/{session_id}", **kw).status_code == 200

    async def prefixes(s: Any) -> list[str]:
        rows = await s.scalars(select(Job.payload).where(Job.kind == "media.delete_video_files"))
        return [x["prefix"] for x in rows]

    # The folder is deleted by the worker (twice, for uploads still running).
    mine = [x for x in _db(prefixes) if str(session_id) in x]
    assert len(mine) == 2 and key.startswith(mine[0])
