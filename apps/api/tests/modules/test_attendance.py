"""Attendance from Jitsi join/leave events (#176): webhook, merging, report, CSV."""

import asyncio
import csv
import io
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from edurima.core.config import Settings
from edurima.core.observability import WEBHOOK_REJECTIONS
from edurima.main import create_app
from edurima.modules.cohorts.attendance import merge_stays
from edurima.modules.cohorts.models import CohortSession
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, _student
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_live_sessions import _enroll, _first_session_id

T0 = datetime(2027, 1, 24, 18, tzinfo=UTC)


def _m(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


# ---------------------------------------------------------------------------
# Merging stays (no database)
# ---------------------------------------------------------------------------


def test_merge_counts_reconnects_once_and_open_stays_until_end() -> None:
    # 0-50, reconnect overlapping by 1 minute (49-90), open stay from 100.
    totals = merge_stays([(_m(49), _m(90)), (_m(0), _m(50)), (_m(100), None)], open_until=_m(120))
    assert totals.minutes == 90 + 20
    assert totals.joins == 3
    assert totals.first_joined_at == _m(0)
    # Still in the room: no "last left" yet.
    assert totals.in_room and totals.last_left_at is None
    # A one-minute overlap is a reconnect, not a second device.
    assert not totals.overlapping


def test_merge_flags_two_devices_at_once() -> None:
    totals = merge_stays([(_m(0), _m(60)), (_m(10), _m(40))], open_until=_m(120))
    assert totals.minutes == 60
    assert totals.overlapping
    assert totals.last_left_at == _m(60)


# ---------------------------------------------------------------------------
# Webhook and report (database)
# ---------------------------------------------------------------------------


@pytest.fixture
def app_settings(settings: Settings) -> Settings:
    return settings.model_copy(
        update={"cookie_secure": False, "hibp_enabled": False, "redis_url": None}
    )


def _jitsi(app_settings: Settings) -> TestClient:
    """A client that calls like the Jitsi event_sync module."""
    client = TestClient(create_app(app_settings))
    # Enter the client so the app's start-up (database engine) runs.
    client.__enter__()
    secret = app_settings.jitsi_webhook_secret.get_secret_value()
    client.headers["Authorization"] = f"Bearer {secret}"
    return client


def _room(session_id: UUID) -> str:
    return _db(
        lambda s: s.scalar(select(CohortSession.room_name).where(CohortSession.id == session_id))
    )


def _event(
    room: str, user_id: UUID | str | None, joined: datetime, left: datetime | None = None
) -> dict:
    occupant: dict = {
        "occupant_jid": "x@meet/abc",
        "name": "Typed Name",
        "joined_at": int(joined.timestamp()),
    }
    if user_id is not None:
        occupant["id"] = str(user_id)
    if left is not None:
        occupant["left_at"] = int(left.timestamp())
    return {
        "event_name": "muc-occupant-joined",
        # XMPP lower-cases room names (seen with the real Prosody, #302).
        "room_name": room.lower(),
        "is_breakout": False,
        "occupant": occupant,
    }


@requires_db
def test_webhook_refuses_missing_or_wrong_token(app_settings: Settings) -> None:
    client = TestClient(create_app(app_settings))
    client.__enter__()
    body = _event("room", uuid4(), _m(0))
    refused = WEBHOOK_REJECTIONS.labels("jitsi")._value
    before = refused.get()
    assert client.post("/integrations/jitsi/events/occupant/joined", json=body).status_code == 401
    r = client.post(
        "/integrations/jitsi/events/occupant/joined",
        json=body,
        headers={"Authorization": "Bearer wrong"},
    )
    assert r.status_code == 401
    # Both feed the WebhookRejected alert (#154).
    assert refused.get() == before + 2


@requires_db
def test_attendance_matches_who_joined(app_settings: Settings) -> None:
    # Students first: signing up makes sure the default tenant exists.
    present, absent = _student(app_settings), _student(app_settings)
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    room = _room(session_id)
    present_id, absent_id = _enroll(present, cohort_id), _enroll(absent, cohort_id)
    jitsi = _jitsi(app_settings)
    start = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=2)
    at = lambda minutes: start + timedelta(minutes=minutes)  # noqa: E731

    def post(kind: str, body: dict) -> None:
        r = jitsi.post(f"/integrations/jitsi/events/occupant/{kind}", json=body)
        assert r.status_code == 204, r.text

    # Present student: 0-30, drops, reconnects 32-60. Events repeat (module
    # retries), and one leave arrives without its join.
    post("joined", _event(room, present_id, at(0)))
    post("joined", _event(room, present_id, at(0)))
    post("left", _event(room, present_id, at(0), at(30)))
    post("left", _event(room, present_id, at(32), at(60)))
    post("left", _event(room, present_id, at(32), at(60)))
    # Ignored without error: unknown room, guest without id, unknown account.
    post("joined", _event("not-a-lecture-room", present_id, at(0)))
    post("joined", _event(room, None, at(0)))
    post("joined", _event(room, uuid4(), at(0)))

    admin = TestClient(create_app(app_settings))
    admin.__enter__()
    rows = admin.get(
        f"/admin/sessions/{session_id}/attendance", headers=_admin_headers(app_settings)
    )
    assert rows.status_code == 200
    by_id = {r["user_id"]: r for r in rows.json()}
    assert set(by_id) == {str(present_id), str(absent_id)}
    assert by_id[str(present_id)]["attended"] is True
    assert by_id[str(present_id)]["minutes"] == 58
    assert by_id[str(present_id)]["joins"] == 2
    assert by_id[str(present_id)]["overlapping"] is False
    assert by_id[str(absent_id)]["attended"] is False
    assert by_id[str(absent_id)]["minutes"] == 0

    # A stay left open is closed when Jitsi destroys the room.
    post("joined", _event(room, absent_id, at(70)))
    r = jitsi.post(
        "/integrations/jitsi/events/room/destroyed",
        json={
            "event_name": "muc-room-destroyed",
            "room_name": room,
            "destroyed_at": int(at(80).timestamp()),
        },
    )
    assert r.status_code == 204
    rows = admin.get(
        f"/admin/sessions/{session_id}/attendance", headers=_admin_headers(app_settings)
    ).json()
    late = next(r for r in rows if r["user_id"] == str(absent_id))
    assert late["minutes"] == 10 and late["in_room"] is False

    # CSV for Excel: BOM, header, one line per person.
    r = admin.get(
        f"/admin/sessions/{session_id}/attendance.csv", headers=_admin_headers(app_settings)
    )
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    text = r.content.decode("utf-8")
    assert text.startswith("\ufeff")
    lines = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    assert lines[0][:4] == ["Name", "Email", "Enrolled", "Attended"]
    assert len(lines) == 3


@requires_db
def test_attendance_is_admin_only_and_in_data_export(app_settings: Settings) -> None:
    student = _student(app_settings)
    _, cohort_id = asyncio.run(_make_cohort())
    session_id = _first_session_id(cohort_id)
    user_id = _enroll(student, cohort_id)
    assert student.get(f"/admin/sessions/{session_id}/attendance").status_code in (401, 403)

    joined = datetime.now(UTC).replace(microsecond=0) - timedelta(minutes=30)
    r = _jitsi(app_settings).post(
        "/integrations/jitsi/events/occupant/joined",
        json=_event(_room(session_id), user_id, joined),
    )
    assert r.status_code == 204
    export = student.get("/me/export").json()
    assert [row["session_id"] for row in export["attendance"]] == [str(session_id)]
