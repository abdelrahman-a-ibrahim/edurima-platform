"""Emails that can wait are spread over days (#414)."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select, update

from edurima.core.config import get_settings
from edurima.core.queue.models import Job
from edurima.core.queue.postgres import claim_jobs, enqueue, run_job
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from tests.conftest import requires_db
from tests.core.test_queue import factory  # noqa: F401

pytestmark = requires_db

INVITATION = "notifications.send_organisation_invitation"


@pytest.fixture
def mailer(monkeypatch: pytest.MonkeyPatch) -> MemoryMailer:
    """Two emails that can wait a day, and a mailer that keeps what it gets."""
    mailer = MemoryMailer()
    settings = get_settings().model_copy(update={"mail_waiting_per_day": 2})
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    monkeypatch.setattr(handlers, "get_settings", lambda: settings)
    return mailer


def _invitation(email: str, days: int = 30) -> dict[str, Any]:
    """The payload that ``organisations`` puts in the queue."""
    return {
        "email": email,
        "locale": "en",
        "name": "Mona",
        "role": "teacher",
        "org_type": "school",
        "organisation": "Nile School",
        "class_name": "7A",
        "expires_at": (datetime.now(UTC) + timedelta(days=days)).isoformat(),
        "link": "https://example.com/en/join",
    }


async def test_the_rest_goes_out_tomorrow(factory: Any, mailer: MemoryMailer) -> None:  # noqa: F811
    async with factory() as s, s.begin():
        for n in range(4):
            await enqueue(s, INVITATION, _invitation(f"{n}@example.com"))
    for job in await claim_jobs(factory):
        await run_job(factory, job)
    assert len(mailer.sent) == 2

    # The others wait for the first hour of the next day (UTC), with no failure noted.
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    async with factory() as s:
        waiting = list(await s.scalars(select(Job).where(Job.status == "queued")))
    assert len(waiting) == 2
    for job in waiting:
        assert timedelta(days=1) <= job.run_at - today <= timedelta(days=1, hours=1)
        assert (job.attempts, job.last_error) == (0, None)

    # What somebody waits for is never held back.
    async with factory() as s, s.begin():
        reset = {"email": "now@example.com", "name": "N", "token": "t", "expires_minutes": 30}
        await enqueue(s, "notifications.send_password_reset_email", reset)
    [urgent] = await claim_jobs(factory)
    assert await run_job(factory, urgent) == "done"
    assert mailer.sent[-1].to == "now@example.com"

    # A day later: yesterday's emails don't count, so the rest goes out.
    async with factory() as s, s.begin():
        await s.execute(
            update(Job)
            .where(Job.status == "done")
            .values(updated_at=Job.updated_at - timedelta(days=1))
        )
        due = datetime.now(UTC) - timedelta(seconds=1)
        await s.execute(update(Job).where(Job.status == "queued").values(run_at=due))
    for job in await claim_jobs(factory):
        assert await run_job(factory, job) == "done"
    assert {m.to for m in mailer.sent if m.to[0].isdigit()} == {
        f"{n}@example.com" for n in range(4)
    }


async def test_an_invitation_that_is_over_sends_nothing(
    factory: Any,  # noqa: F811
    mailer: MemoryMailer,
) -> None:
    async with factory() as s, s.begin():
        await enqueue(s, INVITATION, _invitation("late@example.com", days=-1))
        await enqueue(s, INVITATION, _invitation("good@example.com"))
    for job in await claim_jobs(factory):
        assert await run_job(factory, job) == "done"
    assert [m.to for m in mailer.sent] == ["good@example.com"]
    until = (datetime.now(UTC) + timedelta(days=30)).strftime("%-d %b %Y")
    assert until in mailer.sent[0].text
