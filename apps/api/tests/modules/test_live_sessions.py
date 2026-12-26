"""Live sessions: join windows, Jitsi tickets, instructor controls, calendar, reminders."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.queue.models import Job
from edurima.main import create_app
from edurima.modules.auth.models import User
from edurima.modules.auth.tokens import issue_access_token
from edurima.modules.cohorts import admin as cohort_admin
from edurima.modules.cohorts import handlers as cohort_handlers
from edurima.modules.cohorts import live
from edurima.modules.cohorts.models import CohortSession
from edurima.modules.learning.service import grant_cohort_access
from edurima.modules.notifications.render import render
from tests.conftest import requires_db
from tests.modules.test_billing import _db, _student
from tests.modules.test_catalog_and_seats import _make_cohort

pytestmark = requires_db


@pytest.fixture
def app_settings(settings: Settings) -> Settings:
    return settings.model_copy(
        update={"cookie_secure": False, "hibp_enabled": False, "redis_url": None}
    )


def _first_session_id(cohort_id: UUID) -> UUID:
    return _db(
        lambda s: s.scalar(
            select(CohortSession.id).where(
                CohortSession.cohort_id == cohort_id, CohortSession.position == 1
            )
        )
    )


def _move_session(session_id: UUID, starts_at: datetime, status: str = "scheduled") -> None:
    _db(
        lambda s: s.execute(
            update(CohortSession)
            .where(CohortSession.id == session_id)
            .values(starts_at=starts_at, status=status)
        )
    )


def _make_instructor(app_settings: Settings, client: TestClient) -> tuple[UUID, dict[str, str]]:
    """Turn the client's account into an instructor; returns its id and MFA bearer headers."""
    user_id = UUID(client.get("/me").json()["id"])

    async def promote(s: Any) -> None:
        await s.execute(update(User).where(User.id == user_id).values(role="instructor"))

    _db(promote)
    token = issue_access_token(
        app_settings,
        user_id=user_id,
        tenant_id=DEFAULT_TENANT_ID,
        role="instructor",
        session_id=uuid4(),
        mfa=True,
    )
    return user_id, {"Authorization": f"Bearer {token}"}


def _assign(cohort_id: UUID, user_id: UUID) -> None:
    """Assign an instructor to a cohort directly in the database (#255)."""
    _db(lambda s: cohort_admin.assign_instructor(s, cohort_id, user_id))


def _enroll(client: TestClient, cohort_id: UUID) -> UUID:
    user_id = UUID(client.get("/me").json()["id"])
    _db(
        lambda s: grant_cohort_access(
            s, user_id=user_id, cohort_id=cohort_id, source="manual", order_id=None
        )
    )
    return user_id


def test_join_window_rules(app_settings: Settings) -> None:
    start = datetime(2027, 1, 24, 18, tzinfo=UTC)
    s = CohortSession(starts_at=start, duration_minutes=120, status="scheduled")
    at = lambda minutes: live.join_window(s, app_settings, start + timedelta(minutes=minutes))  # noqa: E731
    assert at(-16).reason == "not_open_yet"
    assert at(-15).open
    # Long overruns are fine until the instructor ends the session...
    assert at(120 + 180).open
    s.status = "ended"
    # ...after which nobody can join.
    assert at(10).reason == "ended"


def test_enrolled_student_gets_personal_jitsi_ticket(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    _move_session(session_id, datetime.now(UTC) + timedelta(minutes=5))
    student = _student(app_settings)
    user_id = _enroll(student, cohort_id)

    r = student.post(f"/sessions/{session_id}/join")
    assert r.status_code == 200
    body = r.json()
    claims = jwt.decode(
        body["jwt"],
        app_settings.jitsi_app_secret.get_secret_value(),
        algorithms=["HS256"],
        audience="jitsi",
    )
    # The ticket is for this room only, names the student, and isn't a moderator.
    assert claims["room"] == body["room"]
    assert claims["context"]["user"]["id"] == str(user_id)
    assert claims["context"]["user"]["moderator"] is False
    assert claims["exp"] - claims["nbf"] <= 6 * 60


def test_not_enrolled_student_cannot_join_or_see_schedule(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    _move_session(session_id, datetime.now(UTC))
    outsider = _student(app_settings)
    assert outsider.post(f"/sessions/{session_id}/join").status_code == 404
    assert outsider.get(f"/me/cohorts/{cohort_id}/calendar.ics").status_code == 404


def test_too_early_and_after_end(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    student = _student(app_settings)
    _enroll(student, cohort_id)
    _move_session(session_id, datetime.now(UTC) + timedelta(hours=2))
    assert student.post(f"/sessions/{session_id}/join").json()["reason"] == "not_open_yet"
    _move_session(session_id, datetime.now(UTC) - timedelta(minutes=30), status="ended")
    assert student.post(f"/sessions/{session_id}/join").json()["reason"] == "ended"


def test_instructor_controls_and_early_entry(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    _move_session(session_id, datetime.now(UTC) + timedelta(hours=2))
    student = _student(app_settings)
    _enroll(student, cohort_id)
    # Students can't start or end sessions.
    assert student.post(f"/instructor/sessions/{session_id}/end").status_code == 403

    # An instructor assigned to this cohort (#255).
    teacher = _student(app_settings)
    teacher_id, headers = _make_instructor(app_settings, teacher)
    _assign(cohort_id, teacher_id)
    with TestClient(create_app(app_settings)) as staff:
        # Staff may enter before the join window opens, as moderators.
        early = staff.post(f"/sessions/{session_id}/join", headers=headers)
        assert early.status_code == 200
        claims = jwt.decode(early.json()["jwt"], options={"verify_signature": False})
        assert claims["context"]["user"]["moderator"] is True
        start = staff.post(f"/instructor/sessions/{session_id}/start", headers=headers)
        assert start.status_code == 204
        end = staff.post(f"/instructor/sessions/{session_id}/end", headers=headers)
        assert end.status_code == 204
    assert student.post(f"/sessions/{session_id}/join").json()["reason"] == "ended"


def test_my_cohorts_and_calendar_export(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    student = _student(app_settings)
    _enroll(student, cohort_id)
    mine = student.get("/me/cohorts").json()
    assert [c["id"] for c in mine] == [str(cohort_id)]
    assert [s["position"] for s in mine[0]["sessions"]] == [1, 2]
    ics = student.get(f"/me/cohorts/{cohort_id}/calendar.ics")
    assert ics.headers["content-type"].startswith("text/calendar")
    assert ics.text.count("BEGIN:VEVENT") == 2 and "room-" not in ics.text


def test_reminders_are_enqueued_once_per_student(app_settings: Settings) -> None:
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    _move_session(session_id, datetime.now(UTC) + timedelta(minutes=50))
    student = _student(app_settings)
    user_id = _enroll(student, cohort_id)

    def count_jobs() -> int:
        """1-hour reminders of this lecture for the student."""
        return int(
            _db(
                lambda s: s.scalar(
                    select(func.count())
                    .select_from(Job)
                    .where(Job.dedupe_key.startswith(f"reminder:1h:{session_id}:{user_id}:"))
                )
            )
        )

    # Running the periodic task twice still produces exactly one 1-hour reminder.
    _db(cohort_handlers.send_session_reminders)
    _db(cohort_handlers.send_session_reminders)
    assert count_jobs() == 1
    # A lecture that moved is reminded again, for its new time (#423).
    _move_session(session_id, datetime.now(UTC) + timedelta(minutes=30))
    _db(cohort_handlers.send_session_reminders)
    assert count_jobs() == 2


@pytest.mark.parametrize("locale", ["en", "ar"])
@pytest.mark.parametrize("kind", ["24h", "1h"])
def test_reminder_templates_render(locale: str, kind: str) -> None:
    ctx: dict[str, Any] = {
        "name": "A",
        "session_title": "S",
        "cohort_name": "C",
        "course_title": "Kubernetes",
        "cohort_starts": "Sun 24 Jan 2027",
        "starts_local": "2027-01-24 20:00",
        "time_left": "in 1 hour",
        "day": "tomorrow",
        "link": "https://www.edurima.com/ar/dashboard",
        "check_link": "https://www.edurima.com/ar/device-check",
    }
    subject, html, text = render(f"session_reminder_{kind}", locale, ctx)
    assert "2027-01-24 20:00" in html and "dashboard" in text and subject
    # Where a new student tries their sound and camera (#467).
    assert "device-check" in html and "device-check" in text
