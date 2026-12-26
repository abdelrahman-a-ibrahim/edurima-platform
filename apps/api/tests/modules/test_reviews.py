"""Reviews of courses (#458): who writes, what visitors see, and what admins can't do."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import Settings
from edurima.core.ids import new_id
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.core.tenancy import current_tenant
from edurima.modules.admin.models import AuditEntry
from edurima.modules.auth.models import User
from edurima.modules.catalog.models import Course
from edurima.modules.certificates.models import Certificate
from edurima.modules.cohorts.models import Cohort, CohortSession, SessionAttendance
from edurima.modules.learning.models import Enrollment
from edurima.modules.reviews.models import Review
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, _student, app_settings  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_family import _add as _add_child
from tests.modules.test_live_sessions import _enroll
from tests.modules.test_waitlist import make_student  # noqa: F401

pytestmark = requires_db

TEXT = {"rating": 5, "text": "Clear and hands-on.", "shown_name": "first", "consent": True}


@pytest.fixture
def group() -> tuple[UUID, UUID]:
    """A course and its group."""
    _, cohort_id = asyncio.run(_make_cohort())
    course_id = _db(lambda s: s.scalar(select(Cohort.course_id).where(Cohort.id == cohort_id)))
    return course_id, cohort_id


@pytest.fixture
def admin(app_settings: Settings) -> tuple[TestClient, dict[str, str]]:  # noqa: F811
    """An admin's client and headers."""
    return _student(app_settings), _admin_headers(app_settings)


def _me(client: TestClient) -> UUID:
    """The id of the client's account."""
    return UUID(client.get("/me").json()["id"])


def _certify(user_id: UUID, course_id: UUID) -> None:
    """The shortest way to have finished a course."""

    async def add(s: Any) -> None:
        s.add(
            Certificate(
                tenant_id=current_tenant(),
                user_id=user_id,
                course_id=course_id,
                code=uuid4().hex[:16].upper(),
                student_name="x",
                public_name="x",
                course_title_en="x",
                course_title_ar="x",
                issued_at=datetime.now(UTC),
            )
        )

    _db(add)


def _graduate(settings: Settings, course_id: UUID) -> TestClient:
    """A student who finished the course."""
    client = _student(settings)
    _certify(_me(client), course_id)
    return client


def _write(client: TestClient, course_id: UUID, child: str = "", **change: Any) -> Any:
    """Write a review, or change it."""
    query = f"?child_id={child}" if child else ""
    return client.put(f"/me/reviews/{course_id}{query}", json={**TEXT, **change})


def _page(client: TestClient, course_id: UUID) -> dict[str, Any]:
    """What visitors see."""
    slug = _db(lambda s: s.scalar(select(Course.slug).where(Course.id == course_id)))
    r = client.get(f"/catalog/courses/{slug}/reviews")
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


def _decide(
    admin: tuple[TestClient, dict[str, str]],
    course_id: UUID,
    status: str = "published",
    reason: str | None = None,
) -> Any:
    """Decide about the newest version of the course's oldest review that waits."""
    client, headers = admin
    row = _db(
        lambda s: s.scalar(
            select(Review)
            .where(Review.course_id == course_id, Review.status == "waiting")
            .order_by(Review.updated_at)
            .limit(1)
        )
    )
    body = {"status": status, "reason": reason, "seen": row.updated_at.isoformat()}
    return client.put(f"/admin/reviews/{row.id}/decision", json=body, headers=headers)


def test_only_whoever_finished_the_course(
    app_settings: Settings,  # noqa: F811
    group: tuple[UUID, UUID],
) -> None:
    course_id, cohort_id = group
    stranger = _student(app_settings)
    assert stranger.get("/me/reviews").json() == []
    assert _write(stranger, course_id).json()["reason"] == "review_unfinished"

    # In the group, but the lectures aren't over.
    student = _student(app_settings)
    _enroll(student, cohort_id)
    assert _write(student, course_id).json()["reason"] == "review_unfinished"

    # Over, and they were absent from all of it.
    past = datetime.now(UTC) - timedelta(days=3)

    async def over(s: Any) -> UUID:
        await s.execute(
            update(CohortSession)
            .where(CohortSession.cohort_id == cohort_id)
            .values(starts_at=past, ended_at=past, status="ended")
        )
        await s.execute(
            update(Enrollment)
            .where(Enrollment.cohort_id == cohort_id)
            .values(created_at=past - timedelta(days=9))
        )
        found = await s.scalar(
            select(CohortSession.id).where(CohortSession.cohort_id == cohort_id).limit(1)
        )
        assert isinstance(found, UUID)
        return found

    lecture = _db(over)
    assert _write(student, course_id).json()["reason"] == "review_unfinished"

    # In at least one lecture: they took the course.
    async def attend(s: Any) -> None:
        s.add(
            SessionAttendance(
                tenant_id=current_tenant(),
                session_id=lecture,
                user_id=_me(student),
                joined_at=past,
                left_at=past + timedelta(hours=1),
            )
        )

    _db(attend)
    [line] = student.get("/me/reviews").json()
    assert (line["course_id"], line["review"]) == (str(course_id), None)
    # Written twice is one review.
    for rating in (3, 4):
        r = _write(student, course_id, rating=rating)
        assert r.status_code == 200, r.text
    [line] = r.json()
    assert (line["review"]["rating"], line["review"]["status"]) == (4, "waiting")


def test_nothing_without_consent(
    app_settings: Settings,  # noqa: F811
    group: tuple[UUID, UUID],
) -> None:
    student = _graduate(app_settings, group[0])
    assert _write(student, group[0], consent=False).status_code == 422
    body = {k: v for k, v in TEXT.items() if k != "consent"}
    assert student.put(f"/me/reviews/{group[0]}", json=body).status_code == 422
    assert student.get("/me/reviews").json()[0]["review"] is None


def test_what_visitors_see(
    app_settings: Settings,  # noqa: F811
    group: tuple[UUID, UUID],
    admin: tuple[TestClient, dict[str, str]],
) -> None:
    course_id = group[0]
    students = [_graduate(app_settings, course_id) for _ in range(4)]
    for client, (rating, shown) in zip(
        students, ((5, "full"), (2, "first"), (4, "none"), (1, "full")), strict=True
    ):
        _db(
            lambda s, c=client: s.execute(
                update(User).where(User.id == _me(c)).values(full_name="Mona Adel Samir")
            )
        )
        assert _write(client, course_id, rating=rating, shown_name=shown).status_code == 200
    # Waiting: nothing shows, except that they are there.
    page = _page(students[0], course_id)
    assert (page["published"], page["waiting"], page["reviews"]) == (0, 4, [])

    for _ in range(2):
        assert _decide(admin, course_id).status_code == 200
    # Two are too few for an average.
    assert _page(students[0], course_id)["average"] is None
    _decide(admin, course_id)
    assert _decide(admin, course_id, "hidden").status_code == 422
    r = _decide(admin, course_id, "hidden", "abuse")
    assert r.json()["hidden_reason"] == "abuse"
    page = _page(students[0], course_id)
    assert (page["average"], page["published"], page["hidden"]) == (3.7, 3, 1)
    assert sorted(x["name"] for x in page["reviews"]) == ["", "Mona", "Mona Adel Samir"]
    # Nothing else about the writers.
    assert set(page["reviews"][0]) == {"id", "rating", "text", "name", "by_guardian", "month"}
    # The writer learns why; the reason is in the audit log.
    assert students[3].get("/me/reviews").json()[0]["review"]["hidden_reason"] == "abuse"
    entry = _db(
        lambda s: s.scalar(
            select(AuditEntry)
            .where(AuditEntry.target_id == r.json()["id"], AuditEntry.action == "review.hide")
            .limit(1)
        )
    )
    assert entry.after["reason"] == "abuse" and entry.after["rating"] == 1


def test_a_change_waits_again_and_taking_back_is_at_once(
    app_settings: Settings,  # noqa: F811
    group: tuple[UUID, UUID],
    admin: tuple[TestClient, dict[str, str]],
) -> None:
    course_id = group[0]
    student = _graduate(app_settings, course_id)
    _write(student, course_id)
    client, headers = admin
    listed = client.get("/admin/reviews", headers=headers).json()
    [old] = [x for x in listed if x["user_id"] == str(_me(student))]
    # Rewritten while the admin was reading: the old text can't publish the new one.
    _write(student, course_id, text="Something else entirely")
    r = client.put(
        f"/admin/reviews/{old['id']}/decision",
        json={"status": "published", "seen": old["updated_at"]},
        headers=headers,
    )
    assert (r.status_code, r.json()["reason"]) == (409, "review_changed")
    _decide(admin, course_id)
    assert _page(student, course_id)["published"] == 1
    _write(student, course_id, text="New words")
    page = _page(student, course_id)
    assert (page["published"], page["waiting"]) == (0, 1)
    _decide(admin, course_id)
    assert student.delete(f"/me/reviews/{course_id}").json()[0]["review"] is None
    assert _page(student, course_id)["published"] == 0
    assert student.delete(f"/me/reviews/{course_id}").status_code == 404

    # Admins only.
    assert student.get("/admin/reviews").status_code == 403
    body = {"status": "published", "seen": old["updated_at"]}
    assert student.put(f"/admin/reviews/{old['id']}/decision", json=body).status_code == 403


def test_a_guardian_writes_for_a_child(
    app_settings: Settings,  # noqa: F811
    group: tuple[UUID, UUID],
    admin: tuple[TestClient, dict[str, str]],
    make_student: Any,  # noqa: F811
) -> None:
    course_id = group[0]
    parent = make_student()
    guardian, child = parent.client, _add_child(parent, full_name="Omar Adel Samir")
    _certify(UUID(child["id"]), course_id)
    [line] = guardian.get("/me/reviews").json()
    assert (line["child_id"], line["child_name"]) == (child["id"], "Omar Adel Samir")
    # The guardian didn't take it themselves; for the child they can write.
    assert _write(guardian, course_id).json()["reason"] == "review_unfinished"
    assert _write(guardian, course_id, child["id"], shown_name="full").status_code == 200
    _decide(admin, course_id)
    [shown] = _page(guardian, course_id)["reviews"]
    # No name at all, whatever was asked for.
    assert (shown["name"], shown["by_guardian"]) == ("", True)
    # Somebody else's child, and the child's own account.
    other = _student(app_settings)
    assert _write(other, course_id, child["id"]).status_code == 404
    assert other.delete(f"/me/reviews/{course_id}?child_id={child['id']}").status_code == 404
    pupil = _graduate(app_settings, course_id)
    _db(
        lambda s: s.execute(
            update(User).where(User.id == _me(pupil)).values(guardian_id=_me(guardian))
        )
    )
    assert _write(pupil, course_id).json()["reason"] == "review_guardian"
    assert pupil.get("/me/reviews").json() == []


def test_unpublished_courses_and_account_deletion(
    app_settings: Settings,  # noqa: F811
    group: tuple[UUID, UUID],
    admin: tuple[TestClient, dict[str, str]],
) -> None:
    course_id = group[0]
    student = _graduate(app_settings, course_id)
    _write(student, course_id)
    _decide(admin, course_id)
    me = _me(student)

    async def both(s: Any) -> dict[str, Any]:
        data = await export_user_data(s, me)
        await erase_user_data(s, me)
        return data

    assert _db(both)["reviews"][0]["text"] == TEXT["text"]
    assert _page(student, course_id)["published"] == 0
    slug = f"draft-{new_id().hex[:8]}"
    _db(
        lambda s: s.execute(
            update(Course).where(Course.id == course_id).values(status="draft", slug=slug)
        )
    )
    assert student.get(f"/catalog/courses/{slug}/reviews").status_code == 404
