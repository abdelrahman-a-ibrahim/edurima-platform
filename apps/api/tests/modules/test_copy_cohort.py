"""Copying a group for the next run of a course (#447)."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import Settings
from edurima.main import create_app
from edurima.modules.admin.models import AuditEntry
from edurima.modules.auth.models import User
from edurima.modules.cohorts.copies import move
from edurima.modules.cohorts.models import CohortInstructor, CohortSession, SessionFile
from tests.conftest import requires_db
from tests.modules.test_admin_cohorts import _course_id, _new_cohort
from tests.modules.test_billing import (  # noqa: F401
    _admin_headers,
    _db,
    _student,
    app_settings,
    student,
)

pytestmark = requires_db


@pytest.fixture
def admin(app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    """A signed-in admin."""
    with TestClient(create_app(app_settings), headers=_admin_headers(app_settings)) as client:
        yield client


def _group(admin: TestClient) -> dict[str, Any]:
    """A group of 7 March 2027 with lectures on 7, 14 (cancelled) and 21 March at 20:00."""
    group = _new_cohort(admin, {}, _course_id(), price_egp_minor=300000).json()
    for title, day in (("One", 7), ("Two", 14), ("Three", 21)):
        made = admin.post(
            f"/admin/cohorts/{group['id']}/sessions",
            json={
                "title_en": title,
                "title_ar": f"{title} ع",
                "starts_at": f"2027-03-{day:02d}T20:00:00+02:00",
                "duration_minutes": 90,
            },
        ).json()
    admin.patch(f"/admin/sessions/{made['sessions'][1]['id']}", json={"status": "cancelled"})
    detail: dict[str, Any] = admin.get(f"/admin/cohorts/{group['id']}").json()
    return detail


def _copy(admin: TestClient, group_id: str, starts_on: str = "2027-05-02", **extra: Any) -> Any:
    """Ask for a copy."""
    body = {
        "slug": f"copy-{uuid4().hex[:8]}",
        "name_en": "Second run",
        "name_ar": "المجموعة الثانية",
        "starts_on": starts_on,
        **extra,
    }
    return admin.post(f"/admin/cohorts/{group_id}/copy", json=body)


def test_local_time_stays_over_a_clock_change() -> None:
    # Cairo is UTC+2 in March and UTC+3 in May.
    march = datetime(2027, 3, 7, 18, tzinfo=UTC)
    assert move(march, 56, "Africa/Cairo") == datetime(2027, 5, 2, 17, tzinfo=UTC)
    assert move(march, 7, "Africa/Cairo") == datetime(2027, 3, 14, 18, tzinfo=UTC)


def test_the_plan_is_copied_and_nothing_else(
    admin: TestClient,
    app_settings: Settings,  # noqa: F811
) -> None:
    group = _group(admin)
    # A teacher, one who stopped teaching, a file and a recording.
    ids = []
    for role in ("instructor", "student"):
        user_id = UUID(_student(app_settings).get("/me").json()["id"])
        ids.append(user_id)
        _db(lambda s, u=user_id, r=role: s.execute(update(User).where(User.id == u).values(role=r)))
    first = UUID(group["sessions"][0]["id"])

    async def _fill(s: Any) -> None:
        tenant = await s.scalar(select(CohortSession.tenant_id).where(CohortSession.id == first))
        for user_id in ids:
            s.add(CohortInstructor(tenant_id=tenant, cohort_id=UUID(group["id"]), user_id=user_id))
        s.add(SessionFile(tenant_id=tenant, session_id=first, name="a.pdf", key="k", bytes=1))
        await s.execute(
            update(CohortSession)
            .where(CohortSession.id == first)
            .values(status="ended", ended_at=datetime.now(UTC), recording_key="rec/x.mp4")
        )

    _db(_fill)

    r = _copy(admin, group["id"])
    assert r.status_code == 201
    copy = r.json()
    assert copy["id"] != group["id"]
    # A draft: nothing is on sale yet.
    assert (copy["status"], copy["seats_taken"], copy["seat_limit"]) == ("draft", 0, 20)
    assert (copy["price_egp_minor"], copy["timezone"]) == (300000, "Africa/Cairo")
    assert admin.get(f"/catalog/cohorts/{copy['slug']}").status_code == 404
    # The cancelled lecture is left out; 20:00 in Cairo is 17:00 UTC in summer.
    assert [
        (x["position"], x["title_en"], x["status"], x["starts_at"], x["has_recording"])
        for x in copy["sessions"]
    ] == [
        (1, "One", "scheduled", "2027-05-02T17:00:00Z", False),
        (2, "Three", "scheduled", "2027-05-16T17:00:00Z", False),
    ]
    assert [i["user_id"] for i in copy["instructors"]] == [str(ids[0])]
    new_ids = [UUID(x["id"]) for x in copy["sessions"]]
    files = select(SessionFile.id).where(SessionFile.session_id.in_(new_ids))
    assert _db(lambda s: s.scalar(files)) is None
    # Each lecture has its own room.
    rooms = select(CohortSession.room_name).where(CohortSession.id.in_([first, *new_ids]))
    assert len(set(_db(lambda s: s.scalars(rooms)))) == 3
    # The original stays as it was, and the copy is in the audit log.
    after = admin.get(f"/admin/cohorts/{group['id']}").json()
    assert len(after["sessions"]) == 3 and after["starts_on"] == "2027-03-07"
    entry = select(AuditEntry).where(
        AuditEntry.action == "cohort.copy", AuditEntry.target_id == UUID(copy["id"])
    )
    assert _db(lambda s: s.scalar(entry)).after["copied_from"] == group["id"]


def test_refusals(admin: TestClient, student: TestClient) -> None:  # noqa: F811
    group = _group(admin)
    past = _copy(admin, group["id"], "2026-01-04")
    assert (past.status_code, past.json()["reason"]) == (400, "past_date")
    taken = _copy(admin, group["id"], slug=group["slug"])
    assert (taken.status_code, taken.json()["reason"]) == (409, "slug_taken")
    assert _copy(admin, str(uuid4())).status_code == 404
    assert _copy(student, group["id"]).status_code == 403
