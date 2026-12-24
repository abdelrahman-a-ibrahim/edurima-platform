"""What protects students aged 9 to 17 (#375); buying and consent have their own tests."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
import pytest

from edurima.core.config import DEFAULT_TENANT_ID
from edurima.core.errors import ConflictError
from edurima.core.names import short_name
from edurima.modules.cohorts.models import Cohort, CohortSession
from edurima.modules.community import spaces
from edurima.modules.learning.models import Enrollment
from tests.conftest import requires_db
from tests.modules.test_auth import PASSWORD
from tests.modules.test_billing import _db
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_family import _add, _born, _login
from tests.modules.test_waitlist import make_student
from tests.modules.test_young_places import _young_group

pytestmark = requires_db

__all__ = ["make_student"]  # the fixture, re-used from the waitlist tests


def _lecture_now(cohort_id: UUID, user_id: str) -> UUID:
    """A lecture that is open now, for an enrolled student."""
    lecture = uuid4()

    async def add(s: Any) -> None:
        s.add(
            CohortSession(
                id=lecture,
                tenant_id=DEFAULT_TENANT_ID,
                cohort_id=cohort_id,
                position=50,
                title_en="Loops",
                title_ar="التكرار",
                starts_at=datetime.now(UTC) - timedelta(minutes=5),
                duration_minutes=60,
                room_name=f"r-{uuid4().hex}",
                status="live",
            )
        )
        s.add(
            Enrollment(
                tenant_id=DEFAULT_TENANT_ID,
                user_id=UUID(user_id),
                cohort_id=cohort_id,
                status="active",
                source="manual",
            )
        )

    _db(add)
    return lecture


def test_short_names() -> None:
    assert short_name("Omar Adel Hassan") == "Omar H."
    assert short_name("سارة") == "سارة"
    assert short_name("") == ""


def test_the_live_room_shows_a_short_name_and_no_email(make_student: Any) -> None:
    guardian, device = make_student(), make_student().client
    child = _add(guardian, full_name="Omar Adel Hassan")
    cohort_id = _young_group()
    _login(device, child["username"])
    joined = device.post(f"/sessions/{_lecture_now(cohort_id, child['id'])}/join")
    assert joined.status_code == 200 and joined.json()["young"] is True
    claims = jwt.decode(joined.json()["jwt"], options={"verify_signature": False})
    person = claims["context"]["user"]
    assert person["name"] == "Omar H." and person["email"] == ""
    assert guardian.email not in str(claims) and person["moderator"] is False


def test_an_adults_room_is_as_before(make_student: Any) -> None:
    student = make_student()
    me = student.client.get("/me").json()
    _, cohort_id = asyncio.run(_make_cohort())
    joined = student.client.post(f"/sessions/{_lecture_now(cohort_id, me['id'])}/join").json()
    claims = jwt.decode(joined["jwt"], options={"verify_signature": False})
    assert joined["young"] is False
    assert claims["context"]["user"]["email"] == student.email


def test_young_students_have_no_community(make_student: Any) -> None:
    device = make_student().client
    child = _add(make_student())
    _login(device, child["username"])
    answers = [
        device.get("/community/spaces"),
        device.get("/community/me"),
        device.get("/community/posts"),
        device.post(
            "/community/posts", json={"space_id": str(uuid4()), "title": "Hi", "body": "Hi"}
        ),
    ]
    assert [(a.status_code, a.json().get("reason")) for a in answers] == [
        (403, "young_account")
    ] * len(answers)


def test_an_own_account_loses_it_when_we_learn_the_age(make_student: Any) -> None:
    student = make_student().client
    assert student.get("/community/spaces").status_code == 200
    student.put("/me/birth-date", json={"birth_date": _born(16)})
    assert student.get("/community/spaces").status_code == 403


def test_a_young_course_gets_no_space() -> None:
    cohort_id = _young_group()

    async def create(s: Any) -> None:
        cohort = await s.get(Cohort, cohort_id)
        await spaces.create(
            s,
            {
                "slug": f"young-{uuid4().hex[:8]}",
                "title_en": "Young",
                "title_ar": "ناشئون",
                "course_id": cohort.course_id,
            },
        )

    with pytest.raises(ConflictError) as refused:
        _db(create)
    assert refused.value.extra["reason"] == "young_course"


def test_we_keep_only_what_is_needed(make_student: Any) -> None:
    guardian = make_student()
    # Extra details are refused or ignored, never stored.
    body = {
        "full_name": "Omar",
        "birth_date": _born(16),
        "username": f"omar.{uuid4().hex[:8]}",
        "password": "Kettle-Orbit-Blue-17",
        "email": "omar@example.com",
        "phone": "+201000000000",
        "school": "A school",
    }
    child = guardian.client.post("/family/children", json=body).json()
    account = guardian.client.get(f"/family/children/{child['id']}/export").json()["account"]
    assert account["email"] is None and not account.get("phone")
    assert "school" not in str(account) and PASSWORD not in str(account)
