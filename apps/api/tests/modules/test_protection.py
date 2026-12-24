"""Capture attempts (#169): reports, the admin's list, privacy and retention."""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update

from edurima.core.config import Settings
from edurima.main import create_app
from edurima.modules.admin.models import AuditEntry
from edurima.modules.protection.models import CaptureEvent
from edurima.modules.protection.service import REVIEW_AFTER, WINDOW, purge_old
from tests.conftest import requires_db
from tests.modules.test_auth import PASSWORD
from tests.modules.test_billing import _admin_headers, _db, app_settings, student  # noqa: F401

pytestmark = requires_db


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    """Every test starts without attempts."""
    _db(lambda s: s.execute(text("DELETE FROM capture_events")))
    yield


@pytest.fixture
def admin(student: TestClient, app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    """An admin with an app of their own: an app's connections belong to one client."""
    with TestClient(create_app(app_settings), headers=_admin_headers(app_settings)) as client:
        yield client


def _age(**by: float) -> None:
    """Make every stored attempt older."""
    ago = timedelta(**by)
    _db(
        lambda s: s.execute(
            update(CaptureEvent).values(
                created_at=CaptureEvent.created_at - ago, updated_at=CaptureEvent.updated_at - ago
            )
        )
    )


def _report(client: TestClient, times: int = 1, **changes: Any) -> str:
    """Separate attempts, minutes apart; returns the last answer's action."""
    body = {"kind": "recording", "platform": "ios", "content_type": "lesson", **changes}
    body.setdefault("content_id", str(uuid4()))
    action = ""
    for _ in range(times):
        _age(minutes=2)
        response = client.post("/me/capture-events", json=body)
        assert response.status_code == 202, response.text
        action = response.json()["action"]
    return action


def _count() -> int:
    """How many attempts are stored."""
    return _db(lambda s: s.scalar(select(func.count()).select_from(CaptureEvent)))  # type: ignore[no-any-return]


def test_repeated_attempts_reach_the_admin(student: TestClient, admin: TestClient) -> None:  # noqa: F811
    assert _report(student, REVIEW_AFTER - 1) == "warn"
    assert admin.get("/admin/capture-reviews").json() == []
    assert _report(student, platform="macos") == "review"

    me = student.get("/me").json()
    [row] = admin.get("/admin/capture-reviews").json()
    assert (row["email"], row["name"]) == (me["email"], me["full_name"])
    assert (row["attempts"], row["platforms"]) == (REVIEW_AFTER, ["ios", "macos"])

    # Reviewed: off the list, in the audit log, and counting starts again.
    done = f"/admin/capture-reviews/{row['user_id']}/done"
    assert admin.post(done).status_code == 204
    assert admin.get("/admin/capture-reviews").json() == []
    entry = _db(
        lambda s: s.scalar(
            select(AuditEntry).where(
                AuditEntry.action == "capture.review", AuditEntry.target_id == UUID(row["user_id"])
            )
        )
    )
    assert entry.after == {"attempts": REVIEW_AFTER}
    assert admin.post(done).status_code == 404
    assert _report(student) == "warn"


def test_one_long_recording_is_one_attempt(student: TestClient) -> None:  # noqa: F811
    _report(student)
    body = {"kind": "recording", "platform": "ios", "content_type": "lesson"}
    # The app repeats itself every 40 seconds while the recorder runs.
    for _ in range(REVIEW_AFTER * 2):
        _age(seconds=40)
        r = student.post("/me/capture-events", json={**body, "content_id": str(uuid4())})
        assert r.json()["action"] == "warn"
    assert _count() == 1


def test_old_attempts_do_not_count(student: TestClient) -> None:  # noqa: F811
    _report(student, REVIEW_AFTER - 1)
    _age(days=WINDOW.days)
    assert _report(student) == "warn"


def test_who_may_do_what(student: TestClient) -> None:  # noqa: F811
    assert student.get("/admin/capture-reviews").status_code == 403
    assert student.post(f"/admin/capture-reviews/{uuid4()}/done").status_code == 403
    body = {"kind": "recording", "platform": "ios", "content_type": "lesson"}
    # An unknown platform, and nobody logged in.
    bad = {**body, "platform": "web", "content_id": str(uuid4())}
    assert student.post("/me/capture-events", json=bad).status_code == 422
    with TestClient(student.app) as visitor:
        good = {**body, "content_id": str(uuid4())}
        assert visitor.post("/me/capture-events", json=good).status_code == 401


def test_export_and_deletion(student: TestClient) -> None:  # noqa: F811
    _report(student, 2)
    exported = student.get("/me/export").json()["capture_events"]
    assert [x["platform"] for x in exported] == ["ios", "ios"]
    assert student.post("/me/delete", json={"password": PASSWORD}).status_code in (200, 204)
    assert _count() == 0


def test_retention(student: TestClient, app_settings: Settings) -> None:  # noqa: F811
    _report(student)
    _age(days=app_settings.retention_capture_days)
    _report(student)
    assert _db(lambda s: purge_old(s, app_settings)) == 1
    assert _count() == 1
