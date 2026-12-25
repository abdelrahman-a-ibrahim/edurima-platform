"""Certificates of completion (#425): issuing, the frozen text, the public check, withdrawing."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.core.queue.models import Job
from edurima.core.queue.registry import JobContext
from edurima.modules.admin.models import AuditEntry
from edurima.modules.auth.models import User
from edurima.modules.certificates.codes import ALPHABET, clean, new_code, show
from edurima.modules.certificates.models import Certificate
from edurima.modules.cohorts.models import CohortSession, SessionAttendance
from edurima.modules.learning.models import Enrollment, LessonProgress
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, _student, app_settings  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_family import _add as _add_child
from tests.modules.test_lessons import _add, _course, _lesson
from tests.modules.test_lessons import _enroll as _enroll_course
from tests.modules.test_live_sessions import _enroll, _first_session_id
from tests.modules.test_waitlist import make_student  # noqa: F401

pytestmark = requires_db


class Panel:
    """The admin's side: calls with an admin's token."""

    def __init__(self, client: TestClient, settings: Settings) -> None:
        self.client, self.headers = client, _admin_headers(settings)

    def rows(self, **item: Any) -> dict[str, Any]:
        """The students of a group or course, by id."""
        r = self.client.get("/admin/certificates", params=item, headers=self.headers)
        assert r.status_code == 200, r.text
        return {x["user_id"]: x for x in r.json()["students"]}

    def issue(self, *users: UUID, **item: Any) -> Any:
        """Give these students a certificate."""
        body = {**{k: str(v) for k, v in item.items()}, "user_ids": [str(u) for u in users]}
        return self.client.post("/admin/certificates", json=body, headers=self.headers)

    def withdraw(self, certificate_id: str) -> int:
        """Withdraw one; returns the status code."""
        r = self.client.post(f"/admin/certificates/{certificate_id}/withdraw", headers=self.headers)
        return int(r.status_code)


@pytest.fixture
def panel(app_settings: Settings) -> Panel:  # noqa: F811
    """An admin at the panel."""
    return Panel(_student(app_settings), app_settings)


def _rename(user_id: UUID, name: str) -> None:
    """Change an account's name directly."""
    _db(lambda s: s.execute(update(User).where(User.id == user_id).values(full_name=name)))


def _group_student(settings: Settings, name: str = "Mona Adel") -> tuple[TestClient, UUID, UUID]:
    """A student in a new group: their client, id and the group's id."""
    _, cohort_id = asyncio.run(_make_cohort())
    student = _student(settings)
    user_id = _enroll(student, cohort_id)
    _rename(user_id, name)
    return student, user_id, cohort_id


# --- Codes --------------------------------------------------------------------------------
def test_codes() -> None:
    codes = {new_code() for _ in range(200)}
    assert len(codes) == 200 and all(len(c) == 16 and set(c) <= set(ALPHABET) for c in codes)
    code = "0123456789ABCDEF"
    assert show(code) == "0123-4567-89AB-CDEF"
    # Read out, typed by hand, in small letters, with letters that look like digits.
    assert clean(" o1l3-4567 89ab-cdef ") == "0113456789ABCDEF"
    assert clean("0123") is None and clean("../../etc/passwd") is None and clean("U" * 16) is None


# --- Issuing ------------------------------------------------------------------------------
def test_the_admin_sees_what_each_student_did(panel: Panel, app_settings: Settings) -> None:  # noqa: F811
    _, user_id, cohort_id = _group_student(app_settings)
    first = _first_session_id(cohort_id)
    start = datetime.now(UTC) - timedelta(hours=3)

    async def held(s: Any) -> None:
        """One lecture took place and the student was there; the other is next week."""
        await s.execute(
            update(CohortSession)
            .where(CohortSession.id == first)
            .values(starts_at=start, status="ended", ended_at=start + timedelta(hours=2))
        )
        await s.execute(
            update(Enrollment)
            .where(Enrollment.user_id == user_id)
            .values(created_at=start - timedelta(days=1))
        )
        s.add(
            SessionAttendance(
                tenant_id=DEFAULT_TENANT_ID,
                session_id=first,
                user_id=user_id,
                joined_at=start,
                left_at=start + timedelta(hours=1),
            )
        )

    _db(held)
    row = panel.rows(cohort_id=cohort_id)[str(user_id)]
    assert (row["name"], row["attended"], row["held"]) == ("Mona Adel", 1, 1)
    assert row["certificate"] is None and row["member"] is True


def test_a_recorded_course(panel: Panel, app_settings: Settings) -> None:  # noqa: F811
    course_id = _course()
    lesson = _lesson(course_id, None)
    _lesson(course_id, None, position=2)
    student = _student(app_settings)
    _enroll_course(student, course_id)
    user_id = UUID(student.get("/me").json()["id"])
    _add(
        LessonProgress(
            tenant_id=DEFAULT_TENANT_ID,
            user_id=user_id,
            lesson_id=lesson,
            completed_at=datetime.now(UTC),
        )
    )
    row = panel.rows(course_id=course_id)[str(user_id)]
    assert (row["lessons_done"], row["lessons"]) == (1, 2)
    issued = panel.issue(user_id, course_id=course_id).json()["students"][0]["certificate"]
    assert student.get("/me/certificates").json() == [issued]
    # The full page is only for its owner and admins.
    path = f"/me/certificates/{issued['id']}"
    assert student.get(path).json() == issued
    assert panel.client.get(path, headers=panel.headers).status_code == 200
    assert _student(app_settings).get(path).status_code == 404


def test_issuing_twice_and_to_strangers(panel: Panel, app_settings: Settings) -> None:  # noqa: F811
    student, user_id, cohort_id = _group_student(app_settings)
    outsider = UUID(_student(app_settings).get("/me").json()["id"])
    # One stranger in the list refuses all of it.
    assert panel.issue(user_id, outsider, cohort_id=cohort_id).status_code == 400
    assert student.get("/me/certificates").json() == []
    first = panel.issue(user_id, cohort_id=cohort_id).json()["students"][0]["certificate"]
    again = panel.issue(user_id, cohort_id=cohort_id).json()["students"][0]["certificate"]
    assert first == again
    # Exactly one of a group and a course; a live course is chosen by its group.
    assert panel.issue(user_id).status_code == 400
    course_id = _db(
        lambda s: s.scalar(select(Certificate.course_id).where(Certificate.user_id == user_id))
    )
    assert panel.issue(user_id, course_id=course_id).status_code == 400
    # Students can't issue or withdraw.
    body = {"cohort_id": str(cohort_id), "user_ids": [str(user_id)]}
    assert student.post("/admin/certificates", json=body).status_code == 403
    assert student.post(f"/admin/certificates/{first['id']}/withdraw").status_code == 403


# --- Checking -----------------------------------------------------------------------------
def test_the_check_page_and_a_later_name_change(
    panel: Panel,
    app_settings: Settings,  # noqa: F811
) -> None:
    student, user_id, cohort_id = _group_student(app_settings)
    issued = panel.issue(user_id, cohort_id=cohort_id).json()["students"][0]["certificate"]
    _rename(user_id, "Somebody Else")
    student.cookies.clear()
    r = student.get(f"/certificates/{issued['code'].lower()}")
    assert r.headers["cache-control"] == "no-store"
    # These fields and no others: no id, email, group or attendance.
    assert r.json() == {
        "code": issued["code"],
        "name": "Mona Adel",
        "course_title_en": "Kubernetes",
        "course_title_ar": "Kubernetes",
        "issued_at": issued["issued_at"],
        "valid": True,
    }
    assert student.get(f"/certificates/{show(new_code())}").status_code == 404
    assert student.get("/certificates/hello").status_code == 404


def test_withdraw_and_issue_again(panel: Panel, app_settings: Settings) -> None:  # noqa: F811
    student, user_id, cohort_id = _group_student(app_settings, "Mona Adl")
    old = panel.issue(user_id, cohort_id=cohort_id).json()["students"][0]["certificate"]
    assert [panel.withdraw(old["id"]) for _ in range(2)] == [204, 204]
    assert student.get("/me/certificates").json() == []
    assert student.get(f"/me/certificates/{old['id']}").status_code == 404
    assert student.get(f"/certificates/{old['code']}").json()["valid"] is False
    # The corrected one has its own code; the old one stays withdrawn.
    _rename(user_id, "Mona Adel")
    new = panel.issue(user_id, cohort_id=cohort_id).json()["students"][0]["certificate"]
    assert new["code"] != old["code"] and new["name"] == "Mona Adel"
    assert student.get(f"/certificates/{old['code']}").json()["valid"] is False

    async def actions(s: Any) -> list[str]:
        rows = await s.scalars(
            select(AuditEntry.action)
            .where(AuditEntry.target_id == str(user_id))
            .order_by(AuditEntry.id)
        )
        return list(rows)

    # Withdrawing twice is one entry.
    assert _db(actions) == ["certificate.issue", "certificate.withdraw", "certificate.issue"]
    assert panel.withdraw(str(uuid4())) == 404


def test_a_minor_shows_a_short_name(panel: Panel, make_student: Any) -> None:  # noqa: F811
    child = _add_child(make_student(), full_name="Omar Adel Hassan")
    course_id, user_id = _course(), UUID(child["id"])
    _add(Enrollment(tenant_id=DEFAULT_TENANT_ID, user_id=user_id, course_id=course_id))
    issued = panel.issue(user_id, course_id=course_id).json()["students"][0]["certificate"]
    # The certificate has the full name; strangers see the short one.
    assert issued["name"] == "Omar Adel Hassan"
    assert panel.client.get(f"/certificates/{issued['code']}").json()["name"] == "Omar H."


# --- The email (#432) ----------------------------------------------------------------------
def _emails(user_id: UUID) -> list[Job]:
    """The emails about this student's certificates, oldest first."""
    query = (
        select(Job)
        .where(
            Job.kind == "notifications.send_certificate",
            Job.payload["user_id"].astext == str(user_id),
        )
        .order_by(Job.created_at)
    )
    return list(_db(lambda s: s.scalars(query)))


def test_one_email_after_a_few_minutes(panel: Panel, app_settings: Settings) -> None:  # noqa: F811
    _, user_id, cohort_id = _group_student(app_settings)
    for _ in range(2):
        issued = panel.issue(user_id, cohort_id=cohort_id).json()["students"][0]["certificate"]
    [job] = _emails(user_id)
    assert job.run_at - datetime.fromisoformat(issued["issued_at"]) == timedelta(minutes=5)
    assert job.payload["name"] == "Mona Adel" and job.payload["student"] == ""
    assert job.payload["link"].endswith(f"/certificates/{issued['id']}")
    # A mistake withdrawn before it left is never announced; the next one is.
    panel.withdraw(issued["id"])
    assert _emails(user_id) == []
    again = panel.issue(user_id, cohort_id=cohort_id).json()["students"][0]["certificate"]
    assert [j.payload["certificate_id"] for j in _emails(user_id)] == [again["id"]]


def test_a_guardian_gets_the_email_and_can_open_it(
    panel: Panel,
    make_student: Any,  # noqa: F811
) -> None:
    guardian = make_student()
    child = _add_child(guardian, full_name="Omar Adel Hassan")
    course_id, user_id = _course(), UUID(child["id"])
    _add(Enrollment(tenant_id=DEFAULT_TENANT_ID, user_id=user_id, course_id=course_id))
    issued = panel.issue(user_id, course_id=course_id).json()["students"][0]["certificate"]
    [job] = _emails(user_id)
    me = guardian.client.get("/me").json()
    assert (job.payload["email"], job.payload["name"]) == (me["email"], me["full_name"])
    assert job.payload["student"] == "Omar Adel Hassan"
    # The link works for the guardian, and not for another one.
    path = f"/me/certificates/{issued['id']}"
    assert guardian.client.get(path).status_code == 200
    assert make_student().client.get(path).status_code == 404


def test_a_school_account_gets_no_email(panel: Panel, app_settings: Settings) -> None:  # noqa: F811
    _, user_id, cohort_id = _group_student(app_settings)
    values = {"email": None, "username": f"s{user_id.hex[:12]}", "school_account": True}
    _db(lambda s: s.execute(update(User).where(User.id == user_id).values(**values)))
    assert panel.issue(user_id, cohort_id=cohort_id).status_code == 200
    assert _emails(user_id) == []


async def test_the_text_in_both_languages(monkeypatch: pytest.MonkeyPatch) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]
    payload = {
        "email": "a@x.com",
        "name": "Mona",
        "course_title": "Kubernetes",
        "link": "https://x",
    }
    for locale, student in (("ar", ""), ("en", "Omar")):
        await handlers.send_certificate(ctx, {**payload, "locale": locale, "student": student})
    own, child = mailer.sent
    assert own.subject == "شهادتك جاهزة: Kubernetes" and "شهادة الإتمام" in own.text
    assert child.subject == "Omar's certificate is ready: Kubernetes" and "to Omar on" in child.text
    # Never more than a certificate of completion.
    for text in (own.text, child.text):
        assert "accredit" not in text.lower() and "معتمدة" not in text


def test_privacy(panel: Panel, app_settings: Settings) -> None:  # noqa: F811
    student, user_id, cohort_id = _group_student(app_settings)
    issued = panel.issue(user_id, cohort_id=cohort_id).json()["students"][0]["certificate"]
    [row] = _db(lambda s: export_user_data(s, user_id))["certificates"]
    assert row["student_name"] == "Mona Adel" and show(row["code"]) == issued["code"]
    _db(lambda s: erase_user_data(s, user_id))
    assert student.get(f"/certificates/{issued['code']}").status_code == 404
