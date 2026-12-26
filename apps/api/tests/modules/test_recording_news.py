"""One email when a lecture's recording can be watched (#455)."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import Settings
from edurima.core.queue.models import Job
from edurima.main import create_app
from edurima.modules.auth.models import User
from edurima.modules.cohorts import recordings
from edurima.modules.cohorts.models import CohortSession
from edurima.modules.learning.models import Enrollment
from tests.conftest import requires_db
from tests.modules.test_billing import (  # noqa: F401
    _admin_headers,
    _db,
    _student,
    app_settings,
    student,
)
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_live_sessions import _enroll, _first_session_id
from tests.modules.test_recordings import _upload

pytestmark = requires_db

Attach = Callable[[], None]


@pytest.fixture
def lecture(student: TestClient) -> UUID:  # noqa: F811
    """A lecture that just took place, in a group with one student."""
    _, cohort_id = asyncio.run(_make_cohort())
    _enroll(student, cohort_id)
    session_id = _first_session_id(cohort_id)
    _change(session_id, starts_at=datetime.now(UTC) - timedelta(hours=3))
    return session_id


@pytest.fixture
def attach(app_settings: Settings, lecture: UUID) -> Attach:  # noqa: F811
    """What an admin does with a finished upload."""

    def run() -> None:
        headers = _admin_headers(app_settings)
        with TestClient(create_app(app_settings)) as admin:
            key = _upload(admin, headers, lecture)
            url = f"/admin/sessions/{lecture}/recording"
            assert admin.put(url, json={"key": key}, headers=headers).status_code == 200

    return run


def _change(session_id: UUID, **values: Any) -> None:
    """Change the lecture directly."""
    _db(
        lambda s: s.execute(
            update(CohortSession).where(CohortSession.id == session_id).values(**values)
        )
    )


def _announce(minutes: int = 11) -> int:
    """Run the job as if this much time had passed."""
    return _db(lambda s: recordings.announce(s, datetime.now(UTC) + timedelta(minutes=minutes)))


def _emails(session_id: UUID) -> list[dict[str, Any]]:
    """Payloads of the emails about this lecture."""
    jobs = _db(
        lambda s: s.scalars(
            select(Job).where(
                Job.kind == "notifications.send_recording_available",
                Job.dedupe_key.startswith(f"recording:{session_id}:"),
            )
        )
    )
    return [job.payload for job in jobs]


def test_each_student_hears_once(attach: Attach, lecture: UUID) -> None:
    attach()
    # An admin still has a moment to take back a wrong file.
    _announce(minutes=5)
    assert _emails(lecture) == []
    _announce()
    [email] = _emails(lecture)
    assert email["link"].endswith(f"/recordings/{lecture}")
    assert email["student"] == ""

    # A better copy isn't news.
    attach()
    _announce()
    assert len(_emails(lecture)) == 1


def test_a_removed_recording_sends_nothing(
    app_settings: Settings,  # noqa: F811
    attach: Attach,
    lecture: UUID,
) -> None:
    attach()
    with TestClient(create_app(app_settings)) as admin:
        admin.delete(f"/admin/sessions/{lecture}/recording", headers=_admin_headers(app_settings))
    _announce()
    assert _emails(lecture) == []


def test_only_students_who_can_watch_it(
    app_settings: Settings,  # noqa: F811
    student: TestClient,  # noqa: F811
    attach: Attach,
    lecture: UUID,
) -> None:
    cohort_id = _db(
        lambda s: s.scalar(select(CohortSession.cohort_id).where(CohortSession.id == lecture))
    )
    refunded, suspended = _student(app_settings), _student(app_settings)
    ids = {}
    for name, client in (("stays", student), ("refunded", refunded), ("suspended", suspended)):
        if client is not student:
            _enroll(client, cohort_id)
        ids[name] = UUID(client.get("/me").json()["id"])
    _db(
        lambda s: s.execute(
            update(Enrollment)
            .where(Enrollment.user_id == ids["refunded"])
            .values(status="refunded")
        )
    )
    _db(
        lambda s: s.execute(update(User).where(User.id == ids["suspended"]).values(is_active=False))
    )
    attach()
    _announce()
    assert [e["user_id"] for e in _emails(lecture)] == [str(ids["stays"])]


def test_an_old_lecture_is_no_news(attach: Attach, lecture: UUID) -> None:
    _change(lecture, starts_at=datetime.now(UTC) - timedelta(days=31))
    attach()
    _announce()
    assert _emails(lecture) == []


def test_a_guardian_reads_it_for_a_child(
    app_settings: Settings,  # noqa: F811
    student: TestClient,  # noqa: F811
    attach: Attach,
    lecture: UUID,
) -> None:
    child = UUID(student.get("/me").json()["id"])
    guardian = UUID(_student(app_settings).get("/me").json()["id"])
    _db(
        lambda s: s.execute(
            update(User)
            .where(User.id == child)
            .values(guardian_id=guardian, email=None, username=f"omar{uuid4().hex[:8]}")
        )
    )
    attach()
    _announce()
    [email] = _emails(lecture)
    assert email["student"]
    # The recording itself opens only for the child.
    assert email["link"].endswith(f"/family/{child}")
