"""Emails about schedule changes (#423): what is sent, to whom, and when nothing is sent."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, update

from edurima.core.config import DEFAULT_TENANT_ID
from edurima.core.queue.models import Job
from edurima.core.queue.registry import JobContext
from edurima.modules.auth.models import User
from edurima.modules.cohorts import admin, changes
from edurima.modules.cohorts.ics import GroupLectures, build_calendar
from edurima.modules.cohorts.models import Cohort, CohortSession
from edurima.modules.cohorts.service import get_schedule
from edurima.modules.learning.models import Enrollment
from edurima.modules.learning.service import grant_cohort_access
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from tests.conftest import requires_db
from tests.modules.test_billing import _db
from tests.modules.test_catalog_and_seats import _make_cohort

pytestmark = requires_db

# Far enough ahead for the normal waiting time to apply.
START = (datetime.now(UTC) + timedelta(days=20)).replace(minute=0, second=0, microsecond=0)
LATER = timedelta(minutes=11)


@pytest.fixture(autouse=True)
def _quiet_database() -> None:
    """Forget changes other tests left behind: the task looks at every group."""
    _db(lambda s: s.execute(update(CohortSession).values(changed_at=None)))


def _group(status: str = "open") -> tuple[UUID, list[UUID]]:
    """A group with two weekly lectures; returns their ids in order."""
    _, cohort_id = asyncio.run(_make_cohort(cohort_status=status, first_lecture_at=START))

    async def ids(s: Any) -> list[UUID]:
        rows = await s.scalars(
            select(CohortSession.id)
            .where(CohortSession.cohort_id == cohort_id)
            .order_by(CohortSession.position)
        )
        return list(rows)

    return cohort_id, _db(ids)


def _person(cohort_id: UUID, *, locale: str = "en", teacher: bool = False) -> UUID:
    """A student (or the instructor) of the group."""

    async def add(s: Any) -> UUID:
        user = User(
            tenant_id=DEFAULT_TENANT_ID,
            email=f"{uuid4().hex[:10]}@example.com",
            full_name="Mona",
            password_hash="x",  # noqa: S106 (nobody logs in with it)
            role="instructor" if teacher else "student",
            locale=locale,
        )
        s.add(user)
        await s.flush()
        if teacher:
            await admin.assign_instructor(s, cohort_id, user.id)
        else:
            await grant_cohort_access(
                s, user_id=user.id, cohort_id=cohort_id, source="manual", order_id=None
            )
        return UUID(str(user.id))

    return _db(add)  # type: ignore[no-any-return]


def _edit(lecture_id: UUID, **values: Any) -> None:
    """What the admin page does when a lecture is changed."""
    _db(lambda s: admin.update_session(s, lecture_id, values))


def _run(after: timedelta = LATER) -> int:
    """Run the periodic task as if ``after`` had passed."""
    return int(_db(lambda s: changes.announce(s, datetime.now(UTC) + after)))


def _emails(cohort_id: UUID) -> dict[str, list[list[dict[str, Any]]]]:
    """Enqueued emails of the group: person -> the change lists they get, oldest first."""

    async def load(s: Any) -> list[Job]:
        rows = await s.scalars(
            select(Job)
            .where(Job.dedupe_key.startswith(f"schedule:{cohort_id}:"))
            .order_by(Job.created_at)
        )
        return list(rows)

    out: dict[str, list[list[dict[str, Any]]]] = {}
    for job in _db(load):
        out.setdefault(job.payload["user_id"], []).append(job.payload["changes"])
    return out


def test_many_edits_become_one_email_per_person() -> None:
    cohort_id, (first, second) = _group()
    student, teacher = _person(cohort_id), _person(cohort_id, teacher=True)
    _edit(first, starts_at=START + timedelta(hours=1))
    _edit(first, starts_at=START + timedelta(hours=2))
    _edit(second, status="cancelled")
    _db(
        lambda s: admin.add_session(
            s,
            cohort_id,
            title_en="Extra",
            title_ar="إضافية",
            starts_at=START + timedelta(days=9),
            duration_minutes=60,
        )
    )
    # Nothing leaves while the admin may still be editing.
    assert _run(timedelta(minutes=5)) == 0 and _emails(cohort_id) == {}
    assert _run() == 2
    emails = _emails(cohort_id)
    assert set(emails) == {str(student), str(teacher)}
    [news] = emails[str(student)]
    assert {x["kind"] for x in news} == {"moved", "cancelled", "added"}
    moved = next(x for x in news if x["kind"] == "moved")
    # The time people knew, not the one in between.
    assert datetime.fromisoformat(moved["before"]) == START
    assert datetime.fromisoformat(moved["after"]) == START + timedelta(hours=2)
    # Told once.
    assert _run() == 0


def test_changes_that_send_nothing() -> None:
    cohort_id, (first, second) = _group()
    _person(cohort_id)
    # Moved and moved back; a new title and length; a lecture added and cancelled again.
    _edit(first, starts_at=START + timedelta(hours=1))
    _edit(first, starts_at=START)
    _edit(second, title_en="Pods in depth", duration_minutes=90)
    extra = _db(
        lambda s: admin.add_session(
            s,
            cohort_id,
            title_en="Extra",
            title_ar="إضافية",
            starts_at=START + timedelta(days=1),
            duration_minutes=60,
        )
    ).id
    _edit(extra, status="cancelled")
    assert _run() == 0 and _emails(cohort_id) == {}


def test_a_draft_stays_quiet_and_publishing_it_too() -> None:
    cohort_id, (first, _) = _group("draft")
    _person(cohort_id, teacher=True)
    _edit(first, starts_at=START + timedelta(days=1))
    assert _run() == 0
    # Opening the group shows the schedule for the first time: no change to report.
    _db(
        lambda s: admin.update_cohort(
            s, cohort_id, {"status": "open"}, course_price_egp_minor=500000
        )
    )
    assert _run() == 0
    # Later changes are reported against the published time.
    _edit(first, starts_at=START + timedelta(days=2))
    assert _run() == 1
    [[[item]]] = _emails(cohort_id).values()
    assert datetime.fromisoformat(item["before"]) == START + timedelta(days=1)


def test_only_people_who_knew_the_old_time_are_told() -> None:
    cohort_id, (first, _) = _group()
    removed = _person(cohort_id)
    _db(
        lambda s: s.execute(
            update(Enrollment).where(Enrollment.user_id == removed).values(status="refunded")
        )
    )
    _edit(first, starts_at=START + timedelta(hours=1))
    # Joined after the change: the welcome email already had the new time.
    _person(cohort_id)
    assert _run() == 0 and _emails(cohort_id) == {}


def test_a_lecture_that_starts_soon_does_not_wait_ten_minutes() -> None:
    cohort_id, (first, _) = _group()
    _person(cohort_id)
    _edit(first, starts_at=datetime.now(UTC) + timedelta(hours=1))
    assert _run(timedelta(minutes=1)) == 0
    assert _run(timedelta(minutes=3)) == 1


def test_a_closed_group_is_left_alone() -> None:
    cohort_id, (first, _) = _group()
    _person(cohort_id)
    _edit(first, status="cancelled")
    _db(
        lambda s: s.execute(update(Cohort).where(Cohort.id == cohort_id).values(status="completed"))
    )
    assert _run() == 0


async def test_the_email_in_both_languages(monkeypatch: pytest.MonkeyPatch) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    payload = {
        "email": "mona@example.com",
        "name": "Mona",
        "course_title": "Kubernetes",
        "cohort_name": "January group",
        "timezone": "Africa/Cairo",
        "link": "https://x/y",
        "changes": [
            {
                "kind": "moved",
                "title_en": "Pods",
                "title_ar": "الحاويات",
                "before": "2027-01-24T18:00:00+00:00",
                "after": "2027-01-25T18:00:00+00:00",
            },
            {
                "kind": "cancelled",
                "title_en": "Nodes",
                "title_ar": "العقد",
                "before": "2027-01-31T18:00:00+00:00",
                "after": None,
            },
        ],
    }
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]
    await handlers.send_schedule_change(ctx, {**payload, "locale": "en"})
    await handlers.send_schedule_change(ctx, {**payload, "locale": "ar"})
    english, arabic = mailer.sent
    assert english.subject == "Your schedule changed: Kubernetes"
    assert "New time: Mon 25 Jan 2027, 20:00 (GMT+2)" in english.text
    assert "Cancelled (it was: Sun 31 Jan 2027, 20:00 (GMT+2))" in english.text
    assert "Times are in Cairo time." in english.text
    assert "الموعد الجديد: الاثنين 25 يناير 2027، 8:00 م (GMT+2)" in arabic.text
    assert "الحاويات" in arabic.text and "القاهرة" in arabic.text


def test_the_calendar_file_moves_events() -> None:
    cohort_id, (first, _) = _group()

    def sequences() -> list[int]:
        """SEQUENCE of every event in the file."""
        lectures = _db(lambda s: get_schedule(s, cohort_id))
        body = build_calendar(
            name="G", groups=[GroupLectures("G", lectures)], dashboard_url="https://x"
        )
        return [int(x.split(":")[1]) for x in body.split("\r\n") if x.startswith("SEQUENCE:")]

    # Pretend the lectures were made an hour ago, then move one.
    _db(
        lambda s: s.execute(
            update(CohortSession)
            .where(CohortSession.cohort_id == cohort_id)
            .values(updated_at=datetime.now(UTC) - timedelta(hours=1))
        )
    )
    before = sequences()
    _edit(first, starts_at=START + timedelta(hours=1))
    assert sequences()[0] > before[0]
