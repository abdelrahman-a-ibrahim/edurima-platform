"""One email when a product opens, as the website promises (#454)."""

import asyncio
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update

from edurima.core.config import Settings
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.core.queue.models import Job
from edurima.main import create_app
from edurima.modules.auth.models import User
from edurima.modules.catalog.models import Course
from edurima.modules.cohorts import launches
from edurima.modules.cohorts.models import Cohort, LaunchAlert
from tests.conftest import requires_db
from tests.modules.test_auth import _ensure_default_tenant
from tests.modules.test_billing import _admin_headers, _db, app_settings, student  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort

pytestmark = requires_db

URL = "/me/launch-alerts"


@pytest.fixture(autouse=True)
def _clean() -> None:
    """Start with nobody waiting and no group open."""
    asyncio.run(_ensure_default_tenant())
    _db(lambda s: s.execute(delete(LaunchAlert)))
    _db(lambda s: s.execute(delete(Job).where(Job.kind == "notifications.send_product_open")))
    _db(lambda s: s.execute(update(Cohort).values(status="draft")))


def _emails() -> list[dict[str, Any]]:
    """Payloads of the emails on their way."""
    jobs = _db(
        lambda s: s.scalars(select(Job).where(Job.kind == "notifications.send_product_open"))
    )
    return [job.payload for job in jobs]


def _open_group(**course: Any) -> UUID:
    """A group that can be booked, of a course with these values."""
    _, cohort_id = asyncio.run(_make_cohort())
    if course:
        chosen = select(Cohort.course_id).where(Cohort.id == cohort_id).scalar_subquery()
        _db(lambda s: s.execute(update(Course).where(Course.id == chosen).values(**course)))
    return cohort_id


def _user_id() -> UUID:
    """The only person who waits."""
    return _db(lambda s: s.scalar(select(LaunchAlert.user_id)))


def test_one_email_when_the_first_group_opens(student: TestClient) -> None:  # noqa: F811
    assert student.get(URL).json() == {"products": [], "can_ask": True}
    # Asking twice is asking once.
    student.put(f"{URL}/live")
    assert student.put(f"{URL}/live").json()["products"] == ["live"]
    assert student.put(f"{URL}/labs").json()["products"] == ["labs", "live"]

    # Nothing to book yet: the request waits.
    assert _db(launches.send_due) == 0

    # Two groups at once, and the job runs twice: still one email.
    _open_group()
    _open_group()
    assert _db(launches.send_due) == 1
    assert _db(launches.send_due) == 0
    [email] = _emails()
    assert email["product"] == "live"
    assert email["link"].endswith("/courses")
    # Labs didn't open.
    assert student.get(URL).json()["products"] == ["labs"]


@pytest.mark.parametrize(
    ("course", "told"),
    [
        ({"kind": "workshop"}, "workshop"),
        # Nobody can see or book these.
        ({"status": "draft"}, None),
        ({"audience": "young"}, None),
    ],
)
def test_only_the_product_that_opened(
    student: TestClient,  # noqa: F811
    course: dict[str, str],
    told: str | None,
) -> None:
    for product in ("live", "workshop"):
        student.put(f"{URL}/{product}")
    _open_group(**course)
    _db(launches.send_due)
    assert [e["product"] for e in _emails()] == ([told] if told else [])


def test_an_admin_announces_what_has_no_groups(
    app_settings: Settings,  # noqa: F811
    student: TestClient,  # noqa: F811
) -> None:
    student.put(f"{URL}/recorded")
    with TestClient(create_app(app_settings), headers=_admin_headers(app_settings)) as admin:
        counts = {c["product"]: c for c in admin.get("/admin/launch-alerts").json()}
        assert counts["recorded"] == {"product": "recorded", "waiting": 1, "automatic": False}
        assert counts["live"]["automatic"]
        _db(launches.send_due)
        assert _emails() == []

        send = "/admin/launch-alerts/recorded/send"
        assert admin.post(send).json() == {"people": 1}
        # A second click finds nobody left to tell.
        assert admin.post(send).json() == {"people": 0}
        assert _db(launches.send_due) == 1
        assert [e["product"] for e in _emails()] == ["recorded"]
        assert admin.get("/admin/audit-log").json()[0]["action"] == "launch.announce"

        # Groups open by themselves, and students can't announce anything.
        assert admin.post("/admin/launch-alerts/live/send").status_code == 422
        assert student.post(send).status_code == 403
        assert student.get("/admin/launch-alerts").status_code == 403


def test_it_can_be_taken_back_and_goes_with_the_account(student: TestClient) -> None:  # noqa: F811
    student.put(f"{URL}/live")
    assert student.delete(f"{URL}/live").json()["products"] == []
    student.put(f"{URL}/live")
    user_id = _user_id()
    exported = _db(lambda s: export_user_data(s, user_id))
    assert exported["launch_alerts"][0]["product"] == "live"
    _db(lambda s: erase_user_data(s, user_id))
    assert _db(lambda s: s.scalar(select(LaunchAlert.id))) is None


def test_suspended_accounts_hear_nothing(student: TestClient) -> None:  # noqa: F811
    student.put(f"{URL}/live")
    user_id = _user_id()
    _db(lambda s: s.execute(update(User).where(User.id == user_id).values(is_active=False)))
    _open_group()
    assert _db(launches.send_due) == 1
    assert _emails() == []


def test_who_can_ask(
    app_settings: Settings,  # noqa: F811
    student: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with TestClient(create_app(app_settings)) as visitor:
        assert visitor.put(f"{URL}/live").status_code == 401
    assert student.put(f"{URL}/everything").status_code == 422

    async def young(*_: object) -> bool:
        return True

    monkeypatch.setattr(launches, "is_young", young)
    assert student.get(URL).json() == {"products": [], "can_ask": False}
    refused = student.put(f"{URL}/live")
    assert (refused.status_code, refused.json()["reason"]) == (403, "young_account")
