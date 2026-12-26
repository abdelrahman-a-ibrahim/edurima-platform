"""The calendar address (#457): what it shows, and when it stops."""

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import Settings
from edurima.core.logging import HideSecretPaths
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.modules.auth.models import User
from edurima.modules.cohorts.models import CalendarAddress, Cohort, CohortSession
from edurima.modules.learning.models import Enrollment
from tests.conftest import requires_db
from tests.modules.test_billing import _db, _student, app_settings  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_live_sessions import (
    _assign,
    _enroll,
    _first_session_id,
    _make_instructor,
)

pytestmark = requires_db


@pytest.fixture
def cohort_id() -> UUID:
    """A new group with lectures."""
    return asyncio.run(_make_cohort())[1]


@pytest.fixture
def student(app_settings: Settings, cohort_id: UUID) -> TestClient:  # noqa: F811
    """A student of the group."""
    client = _student(app_settings)
    _enroll(client, cohort_id)
    return client


def _make(client: TestClient, **kw: Any) -> str:
    """A new address."""
    r = client.post("/me/calendar-address", **kw)
    assert r.status_code == 201, r.text
    path: str = r.json()["path"]
    return path


def _read(client: TestClient, path: str) -> Any:
    """Read it the way a calendar does: without cookies or headers."""
    session = dict(client.cookies)
    client.cookies.clear()
    try:
        assert client.get("/me").status_code == 401
        return client.get(path)
    finally:
        client.cookies.update(session)


def _set(table: Any, row_id: UUID, **values: Any) -> None:
    """Change a row behind the API's back."""
    _db(lambda s: s.execute(update(table).where(table.id == row_id).values(**values)))


def test_it_follows_the_schedule(cohort_id: UUID, student: TestClient) -> None:
    assert student.get("/me/calendar-address").json() == {"since": None}
    path = _make(student)
    assert student.get("/me/calendar-address").json()["since"]
    r = _read(student, path)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar")
    assert "no-store" in r.headers["cache-control"]
    events = r.text.count("BEGIN:VEVENT")
    assert events == 2 and "REFRESH-INTERVAL" in r.text

    # Moved: the same event at its new time. Cancelled: gone.
    lecture = _first_session_id(cohort_id)
    when = datetime(2031, 3, 4, 17, 0, tzinfo=UTC)
    _set(CohortSession, lecture, starts_at=when)
    moved = _read(student, path).text
    assert "DTSTART:20310304T170000Z" in moved and f"UID:{lecture}@edurima.com" in moved
    _set(CohortSession, lecture, status="cancelled")
    assert _read(student, path).text.count("BEGIN:VEVENT") == events - 1
    # Never a way into the room.
    room = _db(lambda s: s.scalar(select(CohortSession.room_name).limit(1)))
    assert room not in moved and "/live/" not in moved
    # A cancelled group disappears with all its lectures.
    _set(Cohort, cohort_id, status="cancelled")
    assert "BEGIN:VEVENT" not in _read(student, path).text


def test_a_new_address_stops_the_old_one(student: TestClient) -> None:
    old = _make(student)
    new = _make(student)
    assert old != new
    assert _read(student, old).status_code == 404 and _read(student, new).status_code == 200
    # Only the hash is stored.
    token = new.removeprefix("/calendar/").removesuffix(".ics")
    stored = _db(lambda s: s.scalars(select(CalendarAddress.token_hash)))
    assert token not in list(stored)
    assert student.delete("/me/calendar-address").status_code == 204
    assert _read(student, new).status_code == 404
    assert _read(student, f"/calendar/{'x' * 43}.ics").status_code == 404


def test_refund_suspension_and_deletion(cohort_id: UUID, student: TestClient) -> None:
    path = _make(student)
    me = UUID(student.get("/me").json()["id"])

    def enrolled(status: str) -> None:
        """Change the student's place."""
        _db(
            lambda s: s.execute(
                update(Enrollment).where(Enrollment.user_id == me).values(status=status)
            )
        )

    enrolled("refunded")
    assert "BEGIN:VEVENT" not in _read(student, path).text
    enrolled("active")
    _set(User, me, is_active=False)
    assert _read(student, path).status_code == 404
    _set(User, me, is_active=True)
    assert "BEGIN:VEVENT" in _read(student, path).text

    async def both(s: Any) -> dict[str, Any]:
        data = await export_user_data(s, me)
        await erase_user_data(s, me)
        return data

    assert len(_db(both)["calendar_address"]) == 1
    assert _read(student, path).status_code == 404


def test_an_instructor_gets_the_groups_they_teach(
    app_settings: Settings,  # noqa: F811
    cohort_id: UUID,
) -> None:
    client = _student(app_settings)
    user_id, headers = _make_instructor(app_settings, client)
    path = _make(client, headers=headers)
    assert "BEGIN:VEVENT" not in _read(client, path).text
    _assign(cohort_id, user_id)
    text = _read(client, path).text
    assert "BEGIN:VEVENT" in text
    # In the language of the account.
    _set(User, user_id, locale="ar")
    assert "محاضرات إديوريما" in _read(client, path).text


def test_one_calendar_cannot_read_forever(student: TestClient) -> None:
    path = _make(student)
    codes = {_read(student, path).status_code for _ in range(61)}
    assert codes == {200, 429}


def test_the_address_stays_out_of_the_access_log() -> None:
    line = '%s - "%s %s HTTP/%s" %d'
    args = ("1.2.3.4", "GET", "/calendar/secret-token.ics?x=1", "1.1", 200)
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, line, args, None)
    assert HideSecretPaths().filter(record)
    assert "secret" not in record.getMessage() and "/calendar/***" in record.getMessage()
