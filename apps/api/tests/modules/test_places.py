"""Places an admin gives, moves and ends (#434): seats, the order, ages, email and audit."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import Settings
from edurima.core.queue.models import Job
from edurima.core.queue.registry import JobContext
from edurima.modules.admin.models import AuditEntry
from edurima.modules.cohorts.models import Cohort
from edurima.modules.learning.models import Enrollment
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, app_settings  # noqa: F401
from tests.modules.test_family import _add as _add_child
from tests.modules.test_refunds import _paid, _refund
from tests.modules.test_series_sales import _group, _recorded, _set_seats, _taken
from tests.modules.test_waitlist import make_student  # noqa: F401
from tests.modules.test_young_places import _young_group

pytestmark = requires_db

WHY = "They asked by phone"


class Desk:
    """The admin's side of one student's places."""

    def __init__(self, client: TestClient, settings: Settings, user_id: UUID) -> None:
        self.client, self.settings, self.user_id = client, settings, user_id
        self.headers = _admin_headers(settings)

    def post(self, path: str = "", *, user_id: UUID | None = None, **body: Any) -> Any:
        """Give (no path), "/move" or "/end"."""
        return self.client.post(
            f"/admin/people/{user_id or self.user_id}/places{path}",
            json={"reason": WHY, **{k: str(v) for k, v in body.items()}},
            headers=self.headers,
        )

    def places(self) -> list[tuple[str, str, bool]]:
        """Item, status and whether an order paid, newest first."""
        r = self.client.get(f"/admin/people/{self.user_id}", headers=self.headers)
        return [(p["item_id"], p["status"], p["ordered"]) for p in r.json()["places"]]


@pytest.fixture
def desk(app_settings: Settings, make_student: Any) -> Desk:  # noqa: F811
    """An admin with a student."""
    client = make_student().client
    return Desk(client, app_settings, UUID(client.get("/me").json()["id"]))


def _second_group(course_id: UUID, seats: int = 5) -> UUID:
    """Another open group of the same course."""
    first, _ = _group()

    async def adopt(s: Any) -> None:
        """Give the new group this course."""
        await s.execute(
            update(Cohort).where(Cohort.id == first).values(course_id=course_id, seat_limit=seats)
        )

    _db(adopt)
    return first


def _status(cohort_id: UUID) -> str:
    """The group's status."""
    return str(_db(lambda s: s.scalar(select(Cohort.status).where(Cohort.id == cohort_id))))


def _emails(user_id: UUID) -> list[dict[str, Any]]:
    """Emails about given and moved places."""
    query = (
        select(Job.payload)
        .where(
            Job.kind == "notifications.send_place", Job.payload["user_id"].astext == str(user_id)
        )
        .order_by(Job.created_at)
    )
    return list(_db(lambda s: s.scalars(query)))


def test_a_free_place_takes_a_seat_and_can_be_ended(desk: Desk) -> None:
    cohort_id, _ = _group()
    assert desk.post(cohort_id=cohort_id).status_code == 204
    assert _taken(cohort_id) == 1
    assert [c["id"] for c in desk.client.get("/me/cohorts").json()] == [str(cohort_id)]
    # Twice is one place.
    assert desk.post(cohort_id=cohort_id).json()["reason"] == "has_place"
    [email] = _emails(desk.user_id)
    assert email["kind"] == "given" and len(email["schedule"]) == 2

    assert desk.post("/end", cohort_id=cohort_id).status_code == 204
    assert _taken(cohort_id) == 0 and desk.client.get("/me/cohorts").json() == []
    assert desk.post("/end", cohort_id=cohort_id).status_code == 404

    async def entries(s: Any) -> list[tuple[str, Any]]:
        rows = await s.scalars(
            select(AuditEntry)
            .where(AuditEntry.target_id == str(desk.user_id))
            .order_by(AuditEntry.id)
        )
        return [(row.action, row.after["reason"]) for row in rows]

    assert _db(entries) == [("place.give", WHY), ("place.end", WHY)]


def test_a_recorded_course(desk: Desk) -> None:
    course_id = _recorded()
    assert desk.post(course_id=course_id).status_code == 204
    assert desk.places() == [(str(course_id), "active", False)]
    assert _emails(desk.user_id)[0]["schedule"] == []
    assert desk.post(course_id=course_id).json()["reason"] == "has_place"
    assert desk.post("/end", course_id=course_id).status_code == 204
    # A live course is given by its group; exactly one of the two ids.
    cohort_id, live = _group()
    assert desk.post(course_id=live).status_code == 404
    assert desk.post(course_id=course_id, cohort_id=cohort_id).status_code == 422
    assert desk.post().status_code == 422
    assert desk.post(cohort_id=uuid4()).status_code == 400


def test_never_more_than_the_seats(desk: Desk) -> None:
    cohort_id, _ = _group()
    limit = _db(lambda s: s.scalar(select(Cohort.seat_limit).where(Cohort.id == cohort_id)))
    _set_seats(cohort_id, limit, "full")
    assert desk.post(cohort_id=cohort_id).json()["code"] == "sold_out"
    # The last seat of a running group: it stays running, and is not on sale again.
    _set_seats(cohort_id, limit - 1, "running")
    assert desk.post(cohort_id=cohort_id).status_code == 204
    assert (_taken(cohort_id), _status(cohort_id)) == (limit, "running")
    for closed in ("draft", "completed", "cancelled", "private"):
        other, _ = _group()
        _set_seats(other, 0, closed)
        assert desk.post(cohort_id=other).status_code == 409


def test_a_refund_after_moves_closes_the_group_they_are_in(desk: Desk) -> None:
    first, course_id = _group()
    second, third = _second_group(course_id), _second_group(course_id)
    order = _paid(desk.client, first)
    for a, b in ((first, second), (second, third)):
        r = desk.post("/move", from_cohort_id=a, to_cohort_id=b)
        assert r.status_code == 204, r.text
    assert [_taken(x) for x in (first, second, third)] == [0, 0, 1]
    assert [c["id"] for c in desk.client.get("/me/cohorts").json()] == [str(third)]
    # What an order paid for isn't ended by hand.
    assert desk.post("/end", cohort_id=third).json()["reason"] == "place_paid"
    r = _refund(desk.client, desk.settings, order["id"], order["amount_minor"], first)
    assert r.status_code == 200, r.text
    assert [_taken(x) for x in (first, second, third)] == [0, 0, 0]
    assert desk.client.get("/me/cohorts").json() == []
    assert [status for _, status, _ in desk.places()] == ["refunded", "moved", "moved"]


def test_moving_there_and_back_keeps_the_order(desk: Desk) -> None:
    first, course_id = _group()
    second = _second_group(course_id)
    order = _paid(desk.client, first)
    desk.post("/move", from_cohort_id=first, to_cohort_id=second)
    desk.post("/move", from_cohort_id=second, to_cohort_id=first)
    assert (_taken(first), _taken(second)) == (1, 0)
    _refund(desk.client, desk.settings, order["id"], order["amount_minor"], first)
    assert _taken(first) == 0


def test_moves_that_are_refused_change_nothing(desk: Desk) -> None:
    first, course_id = _group()
    elsewhere, _ = _group()
    full = _second_group(course_id, seats=1)
    _set_seats(full, 1, "full")
    desk.post(cohort_id=first)

    def move(to: UUID, start: UUID = first) -> Any:
        return desk.post("/move", from_cohort_id=start, to_cohort_id=to)

    assert move(elsewhere).json()["reason"] == "other_course"
    assert move(first).json()["reason"] == "other_course"
    assert move(full).json()["code"] == "sold_out"
    # They aren't in the group they would leave.
    assert move(first, full).json()["reason"] == "has_place"
    assert move(_second_group(course_id), _second_group(course_id)).status_code == 404
    assert (_taken(first), _taken(full)) == (1, 1)


def test_the_freed_seat_goes_to_who_is_waiting(desk: Desk, make_student: Any) -> None:  # noqa: F811
    first, course_id = _group()
    second = _second_group(course_id)
    desk.post(cohort_id=first)
    limit = _db(lambda s: s.scalar(select(Cohort.seat_limit).where(Cohort.id == first)))
    _set_seats(first, limit, "full")
    waiting = make_student()
    assert waiting.join(first).status_code < 300
    desk.post("/move", from_cohort_id=first, to_cohort_id=second)
    # Still taken: it is held for the person who waited.
    assert waiting.place(first)["status"] == "offered" and _taken(first) == limit


def test_moves_in_opposite_directions_at_once(
    app_settings: Settings,  # noqa: F811
    make_student: Any,  # noqa: F811
) -> None:
    first, course_id = _group()
    second = _second_group(course_id)
    # Room for all six in either group: only the locks are on trial.
    room = update(Cohort).where(Cohort.id.in_((first, second))).values(seat_limit=10)
    _db(lambda s: s.execute(room))
    desks = []
    for cohort_id in (first, second) * 3:
        client = make_student().client
        desk = Desk(client, app_settings, UUID(client.get("/me").json()["id"]))
        assert desk.post(cohort_id=cohort_id).status_code == 204
        desks.append((desk, cohort_id, second if cohort_id == first else first))
    with ThreadPoolExecutor(6) as pool:
        codes = list(
            pool.map(
                lambda x: x[0].post("/move", from_cohort_id=x[1], to_cohort_id=x[2]).status_code,
                desks,
            )
        )
    assert codes == [204] * 6 and (_taken(first), _taken(second)) == (3, 3)


def test_who_is_refused(desk: Desk, make_student: Any) -> None:  # noqa: F811
    cohort_id, _ = _group()
    # A child doesn't study adults' courses, whoever gives the place.
    child = UUID(_add_child(make_student())["id"])
    r = desk.post(user_id=child, cohort_id=cohort_id)
    assert (r.status_code, r.json()["reason"]) == (409, "adult_course")
    assert desk.post(user_id=uuid4(), cohort_id=cohort_id).status_code == 404
    path = f"/admin/people/{desk.user_id}/places"
    for tail in ("", "/end"):
        body = {"cohort_id": str(cohort_id), "reason": WHY}
        assert desk.client.post(path + tail, json=body).status_code == 403
    assert _taken(cohort_id) == 0


def test_a_child_gets_a_place_and_the_guardian_hears(desk: Desk, make_student: Any) -> None:  # noqa: F811
    guardian, cohort_id = make_student(), _young_group((9, 11))
    fits, older = (UUID(_add_child(guardian, age=age)["id"]) for age in (10, 14))
    assert desk.post(user_id=fits, cohort_id=cohort_id).status_code == 204
    [email] = _emails(fits)
    assert email["email"] == guardian.email and email["student"]
    assert desk.post(user_id=older, cohort_id=cohort_id).json()["reason"] == "age"


async def test_the_emails(monkeypatch: pytest.MonkeyPatch) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]
    payload = {
        "email": "a@x.com",
        "name": "Mona",
        "student": "",
        "course_title": "Kubernetes",
        "cohort_name": "31 January 2027 group",
        "cohort_starts_on": "2027-01-31",
        "timezone": "Africa/Cairo",
        "schedule": [
            {"title_en": "Pods", "title_ar": "Pods", "starts_at": "2027-01-31T18:00:00+00:00"}
        ],
        "link": "https://x",
    }
    await handlers.send_place(ctx, {**payload, "locale": "ar", "kind": "moved"})
    recorded = {"item_type": "course", "cohort_name": "", "cohort_starts_on": "", "schedule": []}
    await handlers.send_place(
        ctx, {**payload, **recorded, "locale": "en", "kind": "given", "student": "Omar"}
    )
    moved, given = mailer.sent
    assert moved.subject == "مجموعتك الجديدة: Kubernetes" and "8:00 م" in moved.text
    assert "Omar has a place" in given.text and "Group" not in given.text


def test_every_moved_row_keeps_its_order(desk: Desk) -> None:
    first, course_id = _group()
    second = _second_group(course_id)
    order = _paid(desk.client, first)
    desk.post("/move", from_cohort_id=first, to_cohort_id=second)
    rows = _db(
        lambda s: s.execute(
            select(Enrollment.cohort_id, Enrollment.order_id, Enrollment.bought_cohort_id)
            .where(Enrollment.user_id == desk.user_id)
            .order_by(Enrollment.id)
        )
    ).all()
    assert [tuple(r) for r in rows] == [
        (first, UUID(order["id"]), None),
        (second, UUID(order["id"]), first),
    ]
