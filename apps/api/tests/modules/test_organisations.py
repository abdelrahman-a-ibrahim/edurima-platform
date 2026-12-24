"""Organisations and their agreements (#381)."""

from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import Settings
from edurima.modules.catalog.models import Course
from edurima.modules.organisations import agreements
from edurima.modules.organisations.models import Agreement
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, app_settings  # noqa: F401
from tests.modules.test_lessons import _course
from tests.modules.test_waitlist import make_student

pytestmark = requires_db

__all__ = ["make_student"]


@pytest.fixture
def admin(make_student: Any, app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    """An admin on the students' app."""
    app = make_student().client.app
    with TestClient(app, headers=_admin_headers(app_settings)) as client:
        yield client


def new_organisation(admin: TestClient, **fields: Any) -> dict[str, Any]:
    """A school in the admin panel."""
    body = {"name": "Nile School", "org_type": "school", **fields}
    response = admin.post("/admin/organisations", json=body)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def agreement_form(*course_ids: UUID, **fields: Any) -> dict[str, Any]:
    """An agreement that covers today, unless told otherwise."""
    day = agreements.today()
    return {
        "title": "Grades 7 to 9",
        "seats": 30,
        "starts_on": (day - timedelta(days=1)).isoformat(),
        "ends_on": (day + timedelta(days=30)).isoformat(),
        "course_ids": [str(c) for c in course_ids],
        **fields,
    }


def new_agreement(
    admin: TestClient, organisation_id: str, *course_ids: UUID, active: bool = True, **fields: Any
) -> dict[str, Any]:
    """An agreement in the admin panel, active by default."""
    url = f"/admin/organisations/{organisation_id}/agreements"
    response = admin.post(url, json=agreement_form(*course_ids, **fields))
    assert response.status_code == 201, response.text
    made: dict[str, Any] = response.json()
    if active:
        response = admin.post(f"/admin/agreements/{made['id']}/activate")
        assert response.status_code == 200, response.text
        made = response.json()
    return made


def _log(admin: TestClient, target_type: str, target_id: str) -> list[dict[str, Any]]:
    """Audit entries of one record, oldest first."""
    url = f"/admin/audit-log?target_type={target_type}&target_id={target_id}"
    entries: list[dict[str, Any]] = admin.get(url).json()
    return entries[::-1]


def test_the_state_follows_the_dates() -> None:
    day = date(2027, 2, 1)

    def state(status: str, starts: int, ends: int) -> str:
        return agreements.state_of(
            Agreement(
                status=status,
                starts_on=day + timedelta(days=starts),
                ends_on=day + timedelta(days=ends),
            ),
            day,
        )

    assert state("draft", -1, 1) == "draft"
    assert state("active", 1, 5) == "upcoming"
    # The first and the last day both count.
    assert state("active", 0, 5) == state("active", -5, 0) == "running"
    assert state("active", -5, -1) == "finished"
    assert state("ended", -1, 1) == "ended"


def test_an_admin_keeps_organisations(admin: TestClient) -> None:
    made = new_organisation(admin, contact_email="  ", contact_name="Mona")
    assert (made["contact_email"], made["agreements"], made["running"]) == (None, [], 0)
    url = f"/admin/organisations/{made['id']}"
    body = {"name": "Nile Schools", "org_type": "school", "contact_email": "m@nile.example"}
    saved = admin.put(url, json=body).json()
    assert (saved["name"], saved["contact_email"]) == ("Nile Schools", "m@nile.example")
    # Saving the same again adds nothing to the log.
    admin.put(url, json=body)
    log = _log(admin, "organisation", made["id"])
    assert [e["action"] for e in log] == ["organisation.create", "organisation.update"]
    assert log[1]["before"]["name"] == "Nile School"
    # The log is kept for good: it never says who the contact person is.
    assert log[1]["after"]["contact"] == "changed"
    assert "nile.example" not in str(log) and "Mona" not in str(log)

    admin.put(url, json={**body, "archived": True})
    ids = {o["id"] for o in admin.get("/admin/organisations?limit=200").json()}
    assert made["id"] not in ids
    archived = admin.get("/admin/organisations?archived=true&limit=200").json()
    assert made["id"] in {o["id"] for o in archived}


def test_an_agreement_from_draft_to_its_end(admin: TestClient) -> None:
    organisation, course_id, second = new_organisation(admin), _course(), _course()
    draft = new_agreement(admin, organisation["id"], active=False)
    assert draft["state"] == "draft"
    url = f"/admin/agreements/{draft['id']}"
    # Without courses there is nothing to give access to.
    assert admin.post(f"{url}/activate").json()["reason"] == "courses_missing"
    admin.put(url, json=agreement_form(course_id))
    assert admin.post(f"{url}/activate").json()["state"] == "running"
    assert admin.post(f"{url}/activate").json()["reason"] == "agreement_not_draft"
    detail = admin.get(f"/admin/organisations/{organisation['id']}").json()
    assert detail["running"] == 1 and detail["agreements"][0]["course_ids"] == [str(course_id)]

    # Extended, with another course, while it runs.
    later = (agreements.today() + timedelta(days=90)).isoformat()
    changed = admin.put(url, json=agreement_form(second, course_id, ends_on=later, seats=50))
    assert (changed.json()["seats"], changed.json()["ends_on"]) == (50, later)
    assert set(changed.json()["course_ids"]) == {str(course_id), str(second)}

    # An organisation can't disappear while its students learn.
    body = {"name": "Nile School", "org_type": "school", "archived": True}
    refused = admin.put(f"/admin/organisations/{organisation['id']}", json=body)
    assert refused.json()["reason"] == "agreement_running"

    assert admin.post(f"{url}/end").json()["state"] == "ended"
    assert admin.post(f"{url}/end").json()["reason"] == "agreement_not_active"
    assert admin.put(url, json=agreement_form(course_id)).json()["reason"] == "agreement_ended"
    assert admin.put(f"/admin/organisations/{organisation['id']}", json=body).status_code == 200
    log = _log(admin, "agreement", draft["id"])
    assert [e["action"] for e in log] == [
        "agreement.create",
        "agreement.update",
        "agreement.activate",
        "agreement.update",
        "agreement.end",
    ]
    # The log shows what changed, and only that.
    assert set(log[3]["after"]) == {"seats", "ends_on", "course_ids"}


def test_only_published_courses_go_out(admin: TestClient) -> None:
    organisation, course_id = new_organisation(admin), _course()
    hide = update(Course).where(Course.id == course_id).values(status="draft")
    _db(lambda s: s.execute(hide))
    draft = new_agreement(admin, organisation["id"], course_id, active=False)
    refused = admin.post(f"/admin/agreements/{draft['id']}/activate")
    assert (refused.status_code, refused.json()["reason"]) == (409, "course_not_published")


@pytest.mark.parametrize(
    "changes",
    [
        {"seats": 0},
        {"title": "  "},
        {"starts_on": "2027-02-02", "ends_on": "2027-02-01"},
    ],
)
def test_bad_agreements_are_refused(admin: TestClient, changes: dict[str, Any]) -> None:
    organisation = new_organisation(admin)
    url = f"/admin/organisations/{organisation['id']}/agreements"
    assert admin.post(url, json=agreement_form(**changes)).status_code == 422
    assert admin.post(url, json=agreement_form(uuid4())).status_code == 404


def test_only_admins(admin: TestClient, make_student: Any) -> None:
    organisation = new_organisation(admin)
    agreement = new_agreement(admin, organisation["id"], active=False)
    student = make_student().client
    body = {"name": "Mine", "org_type": "school"}
    for response in (
        student.get("/admin/organisations"),
        student.get(f"/admin/organisations/{organisation['id']}"),
        student.post("/admin/organisations", json=body),
        student.put(f"/admin/organisations/{organisation['id']}", json=body),
        student.post(f"/admin/agreements/{agreement['id']}/activate"),
        student.post(f"/admin/agreements/{agreement['id']}/end"),
        student.put(f"/admin/agreements/{agreement['id']}", json=agreement_form()),
    ):
        assert response.status_code == 403
    status = select(Agreement.status).where(Agreement.id == UUID(agreement["id"]))
    assert _db(lambda s: s.scalar(status)) == "draft"
