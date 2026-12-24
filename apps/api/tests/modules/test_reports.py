"""A guardian reads a child's progress, and the weekly email (#378)."""

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import DEFAULT_TENANT_ID, Settings, get_settings
from edurima.modules.cohorts.models import CohortSession, SessionAttendance
from edurima.modules.learning.models import Enrollment
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from edurima.modules.points.service import week_start
from edurima.modules.reports import weekly
from edurima.modules.reports.models import WeeklyEmail
from edurima.modules.reports.privacy import erase_weekly_email, export_weekly_email
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, app_settings  # noqa: F401
from tests.modules.test_exercises import _question, _write
from tests.modules.test_family import _add, _login
from tests.modules.test_lessons import _add as _save
from tests.modules.test_lessons import _course, _lesson
from tests.modules.test_waitlist import make_student
from tests.modules.test_young_places import _jobs, _young_group

pytestmark = requires_db

__all__ = ["make_student"]


@pytest.fixture
def admin(make_student: Any, app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    """An admin on the students' app."""
    app = make_student().client.app
    with TestClient(app, headers=_admin_headers(app_settings)) as client:
        yield client


def _place(user_id: UUID, days_ago: int = 30, **place: UUID) -> None:
    """A place in a group or course since some days ago."""
    since = datetime.now(UTC) - timedelta(days=days_ago)
    _save(Enrollment(tenant_id=DEFAULT_TENANT_ID, user_id=user_id, created_at=since, **place))


def _lectures(cohort_id: UUID, *plan: tuple[datetime, str]) -> list[UUID]:
    """Move the group's two lectures to these times and states; returns their ids."""
    query = select(CohortSession.id).where(CohortSession.cohort_id == cohort_id)
    ids = list(_db(lambda s: s.scalars(query.order_by(CohortSession.position))))
    for lecture_id, (starts_at, status) in zip(ids, plan, strict=True):
        ended = starts_at + timedelta(minutes=70) if status == "ended" else None
        values = {
            "starts_at": starts_at,
            "status": status,
            "ended_at": ended,
            "duration_minutes": 60,
        }
        change = update(CohortSession).where(CohortSession.id == lecture_id).values(**values)
        _db(lambda s, change=change: s.execute(change))
    return ids


def _attend(lecture_id: UUID, user_id: UUID, start: datetime, minutes: int | None) -> None:
    """One stay in the room; None means the leave event was lost."""
    left = None if minutes is None else start + timedelta(minutes=minutes)
    _save(
        SessionAttendance(
            tenant_id=DEFAULT_TENANT_ID,
            session_id=lecture_id,
            user_id=user_id,
            joined_at=start,
            left_at=left,
        )
    )


def _states(guardian: Any, child: dict[str, Any]) -> list[tuple[str, int]]:
    """State and minutes of each lecture in the child's only group."""
    body = guardian.client.get(f"/family/children/{child['id']}/progress").json()
    return [(x["state"], x["minutes"]) for x in body["groups"][0]["lectures"]]


# --- The page --------------------------------------------------------------------------------
def test_a_guardian_sees_the_whole_picture(admin: TestClient, make_student: Any) -> None:
    guardian, device = make_student(), make_student().client
    child = _add(guardian)
    child_id = UUID(child["id"])
    _login(device, child["username"])
    cohort_id, course_id = _young_group(), _course()
    _place(child_id, cohort_id=cohort_id)
    _place(child_id, course_id=course_id)
    now = datetime.now(UTC)
    yesterday, tomorrow = now - timedelta(days=1), now + timedelta(days=1)
    [first, second] = _lectures(cohort_id, (yesterday, "ended"), (tomorrow, "scheduled"))
    _attend(first, child_id, yesterday, 45)
    lesson_id = _lesson(course_id, None)
    _lesson(course_id, None, position=2)
    device.put(f"/lessons/{lesson_id}/progress", json={"completed": True})
    made = _write(admin, course_id, questions=[_question(), _question()])
    q = made["questions"][0]
    answers = {"answers": {q["id"]: [q["options"][0]["id"]]}}
    assert device.post(f"/exercises/{made['id']}/attempts", json=answers).status_code == 200

    response = guardian.client.get(f"/family/children/{child['id']}/progress")
    body = response.json()
    assert body["full_name"] == "Omar"
    [group] = body["groups"]
    assert (group["attended"], group["held"]) == (1, 1)
    assert [(x["state"], x["minutes"]) for x in group["lectures"]] == [
        ("attended", 45),
        ("coming", 0),
    ]
    assert body["next_lecture"]["id"] == str(second)
    assert body["next_lecture"]["timezone"] == "Africa/Cairo"
    [course] = body["courses"]
    assert (course["done"], course["lessons"], course["percent"]) == (1, 2, 50)
    [exercise] = body["exercises"]
    assert (exercise["best"], exercise["questions"], exercise["tries_used"]) == (1, 2, 1)
    assert body["points"]["total"] >= 5
    # A summary only: no questions, no answers, no room name.
    assert "Which index" not in response.text and "room" not in response.text


def test_only_their_own_children(make_student: Any) -> None:
    guardian, stranger, device = make_student(), make_student(), make_student().client
    child, sibling = _add(guardian), _add(guardian, full_name="Laila")
    url = f"/family/children/{child['id']}/progress"
    assert stranger.client.get(url).status_code == 404
    # A child reads their own dashboard, not a brother's or sister's report.
    _login(device, sibling["username"])
    assert device.get(url).status_code == 404
    device.cookies.clear()
    assert device.get(url).status_code == 401

    # A group with another student in it: nothing about them.
    cohort_id = _young_group()
    _place(UUID(child["id"]), cohort_id=cohort_id)
    _place(UUID(sibling["id"]), cohort_id=cohort_id)
    text = guardian.client.get(url).text
    assert "Laila" not in text and sibling["id"] not in text


def test_an_absence_is_only_a_lecture_that_took_place(make_student: Any) -> None:
    guardian = make_student()
    child = _add(guardian)
    child_id, cohort_id = UUID(child["id"]), _young_group()
    _place(child_id, days_ago=10, cohort_id=cohort_id)
    now = datetime.now(UTC)
    long_ago, recent = now - timedelta(days=20), now - timedelta(days=5)

    # Before the child joined: not shown. Over and not attended: missed.
    _lectures(cohort_id, (long_ago, "ended"), (recent, "ended"))
    assert _states(guardian, child) == [("missed", 0)]
    # Nobody started it: we don't say the child was absent.
    _lectures(cohort_id, (long_ago, "ended"), (recent, "scheduled"))
    assert _states(guardian, child) == [("unknown", 0)]
    _lectures(cohort_id, (long_ago, "ended"), (recent, "cancelled"))
    assert _states(guardian, child) == [("cancelled", 0)]
    # Running now.
    [_, running] = _lectures(cohort_id, (long_ago, "ended"), (now - timedelta(minutes=30), "live"))
    assert _states(guardian, child) == [("open", 0)]
    _attend(running, child_id, now - timedelta(minutes=30), None)
    [(state, minutes)] = _states(guardian, child)
    assert state == "open" and 29 <= minutes <= 31
    # The leave event was lost and nobody ended it: counted to the planned end, not for days.
    start = now - timedelta(days=2)
    _lectures(cohort_id, (long_ago, "ended"), (start, "live"))
    _db(
        lambda s: s.execute(
            update(SessionAttendance)
            .where(SessionAttendance.session_id == running)
            .values(joined_at=start)
        )
    )
    assert _states(guardian, child) == [("attended", 60)]


def test_a_child_without_courses(make_student: Any) -> None:
    guardian = make_student()
    child = _add(guardian)
    body = guardian.client.get(f"/family/children/{child['id']}/progress").json()
    assert body["next_lecture"] is None
    assert body["groups"] == body["courses"] == body["exercises"] == []
    assert body["points"] == {"this_week": 0, "total": 0}


# --- The weekly email ------------------------------------------------------------------------
THIS_WEEK = week_start()
SATURDAY_NOON = THIS_WEEK + timedelta(hours=12)


def _mark(guardian_id: UUID) -> date | None:
    """The last week this guardian was handled."""
    query = select(WeeklyEmail.last_week).where(WeeklyEmail.user_id == guardian_id)
    week: date | None = _db(lambda s: s.scalar(query))
    return week


def _queue_all(now: datetime) -> None:
    """Run the periodic task until nobody is left (other tests leave guardians behind)."""
    while _db(lambda s: weekly.queue_due(s, now)):
        pass


def _send(guardian_id: UUID) -> bool:
    """Run one guardian's job for this week."""
    sent: bool = _db(
        lambda s: weekly.email_guardian(s, get_settings(), guardian_id, THIS_WEEK.date())
    )
    return sent


def _week_of(guardian: Any) -> tuple[UUID, UUID]:
    """A child who was at a lecture last week: (guardian id, child id)."""
    child_id, cohort_id = UUID(_add(guardian)["id"]), _young_group()
    _place(child_id, days_ago=60, cohort_id=cohort_id)
    start = week_start(back=1) + timedelta(days=2)
    [lecture, _] = _lectures(
        cohort_id, (start, "ended"), (datetime.now(UTC) + timedelta(days=3), "scheduled")
    )
    _attend(lecture, child_id, start, 60)
    return UUID(guardian.client.get("/me").json()["id"]), child_id


def test_the_email_goes_out_once_on_saturday(make_student: Any) -> None:
    guardian = make_student()
    guardian_id, _ = _week_of(guardian)
    alone = UUID(make_student().client.get("/me").json()["id"])
    # Too early on Saturday, and too late in the week.
    for moment in (THIS_WEEK + timedelta(hours=9), THIS_WEEK + timedelta(days=3)):
        assert _db(lambda s, moment=moment: weekly.queue_due(s, moment)) == 0
    assert _mark(guardian_id) is None
    _queue_all(SATURDAY_NOON)
    assert _mark(guardian_id) == THIS_WEEK.date()
    # Somebody without children gets nothing.
    assert _mark(alone) is None


def test_what_the_email_says(make_student: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    guardian = make_student()
    guardian_id, _ = _week_of(guardian)
    # A second child with no courses has nothing to report.
    _add(guardian, full_name="Laila")
    assert _send(guardian_id) is True
    [mail] = _jobs("send_weekly_report", "email", guardian.email)
    [child] = mail["children"]
    assert (child["name"], child["attended"], child["held"]) == ("Omar", 1, 1)
    assert child["next"] is not None and mail["settings_link"].endswith("/family#weekly-email")
    # The same week again: the queue keeps one.
    _send(guardian_id)
    assert len(_jobs("send_weekly_report", "email", guardian.email)) == 1

    # Rendered in both languages.
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    ctx: Any = None
    for locale, line in (("en", "Lectures attended: 1 of 1"), ("ar", "حضور المحاضرات: 1 من 1")):
        _db(lambda _s, locale=locale: handlers.send_weekly_report(ctx, {**mail, "locale": locale}))
        assert line in mailer.sent[-1].text and "Omar" in mailer.sent[-1].subject


def test_no_email_without_the_guardian_or_news(make_student: Any) -> None:
    guardian = make_student()
    guardian_id, child_id = _week_of(guardian)
    url = "/family/weekly-email"
    assert guardian.client.get(url).json() == {"wanted": True}
    assert guardian.client.put(url, json={"wanted": False}).json() == {"wanted": False}
    assert guardian.client.get(url).json() == {"wanted": False}
    _queue_all(SATURDAY_NOON)
    assert _mark(guardian_id) is None and _send(guardian_id) is False
    guardian.client.put(url, json={"wanted": True})
    # A stopped account isn't reported.
    guardian.client.delete(f"/family/children/{child_id}/consent")
    assert _send(guardian_id) is False
    # Nothing happened, and nothing is planned.
    quiet = make_student()
    _add(quiet)
    assert _send(UUID(quiet.client.get("/me").json()["id"])) is False


def test_the_choice_is_personal_data(make_student: Any) -> None:
    guardian = make_student()
    user_id = UUID(guardian.client.get("/me").json()["id"])
    guardian.client.put("/family/weekly-email", json={"wanted": False})
    assert _db(lambda s: export_weekly_email(s, user_id)) == {"wanted": False}
    _db(lambda s: erase_weekly_email(s, user_id))
    assert _db(lambda s: export_weekly_email(s, user_id)) == {"wanted": True}
