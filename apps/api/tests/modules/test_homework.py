"""Homework (#456): who gives it, who hands in, who reads, and who gets which email."""

import asyncio
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from edurima.core.antivirus import EICAR, TestStringScanner
from edurima.core.config import Settings
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.core.queue.models import Job
from edurima.core.storage import MemoryStorage
from edurima.modules.auth.models import User
from edurima.modules.cohorts.models import Cohort
from edurima.modules.homework import files, waiting
from edurima.modules.homework.models import Homework, HomeworkFile, HomeworkWork
from edurima.modules.learning.models import Enrollment
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, _student, app_settings  # noqa: F401
from tests.modules.test_catalog_and_seats import _make_cohort
from tests.modules.test_family import _add as _add_child
from tests.modules.test_live_sessions import _assign, _enroll, _make_instructor
from tests.modules.test_waitlist import make_student  # noqa: F401

pytestmark = requires_db

Staff = tuple[TestClient, dict[str, str]]


def _day(days: int = 7) -> str:
    """A day from now."""
    return (date.today() + timedelta(days=days)).isoformat()


@pytest.fixture
def cohort_id() -> UUID:
    """A new group."""
    return asyncio.run(_make_cohort())[1]


@pytest.fixture
def teacher(app_settings: Settings, cohort_id: UUID) -> Staff:  # noqa: F811
    """The group's instructor: a client and its headers."""
    client = _student(app_settings)
    user_id, headers = _make_instructor(app_settings, client)
    _assign(cohort_id, user_id)
    return client, headers


@pytest.fixture
def student(app_settings: Settings, cohort_id: UUID) -> TestClient:  # noqa: F811
    """A student of the group."""
    client = _student(app_settings)
    _enroll(client, cohort_id)
    return client


def _give(who: Staff, cohort: UUID, key: UUID | None = None, **change: str) -> Any:
    """Give homework, or change it."""
    client, headers = who
    body = {"title": "Deploy an app", "body": "Write a manifest.", "last_day": _day(), **change}
    return client.put(f"/cohorts/{cohort}/homework/{key or uuid4()}", json=body, headers=headers)


def _answer(who: Staff, work: dict[str, Any], result: str, comment: str = "") -> Any:
    """Answer the version of the work that was read."""
    client, headers = who
    body = {"result": result, "comment": comment, "seen": work["handed_in_at"]}
    return client.put(f"/homework-works/{work['id']}/answer", json=body, headers=headers)


def _works(who: Staff, homework: str) -> dict[str, Any]:
    """What the instructor sees of one homework."""
    client, headers = who
    r = client.get(f"/homework/{homework}/works", headers=headers)
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


def _emails(prefix: str) -> list[dict[str, Any]]:
    """Payloads of the emails with this dedupe key, oldest first."""
    rows = _db(
        lambda s: s.scalars(select(Job).where(Job.dedupe_key.startswith(prefix)).order_by(Job.id))
    )
    return [row.payload for row in rows]


def _storage(client: TestClient) -> MemoryStorage:
    """The in-memory bucket behind a test app."""
    storage = client.app.state.storage  # type: ignore[attr-defined]
    assert isinstance(storage, MemoryStorage)
    return storage


def _upload(client: TestClient, homework: str, name: str = "app.yaml", data: bytes = b"x") -> Any:
    """Sign, upload and attach one file."""
    base = f"/homework/{homework}/files"
    ticket = client.post(f"{base}/upload", json={"name": name, "size": len(data)})
    assert ticket.status_code == 200, ticket.text
    key = ticket.json()["key"]
    _storage(client).put(key, data, "application/octet-stream")
    return client.post(base, json={"name": name, "key": key})


def _scan(client: TestClient, file_id: str) -> None:
    """Run the worker's scan of one file."""
    _db(lambda s: files.scan(s, _storage(client), TestStringScanner(), UUID(file_id)))


def _set(row: Any, row_id: str | UUID, **values: Any) -> None:
    """Change a row behind the API's back."""
    _db(lambda s: s.execute(update(row).where(row.id == UUID(str(row_id))).values(**values)))


def test_from_the_first_email_to_accepted(
    cohort_id: UUID, teacher: Staff, student: TestClient
) -> None:
    key = uuid4()
    # A double click gives one homework and one email.
    for _ in range(2):
        r = _give(teacher, cohort_id, key)
        assert r.status_code == 200, r.text
        [given] = r.json()
    assert (given["students"], given["handed_in"], given["waiting"]) == (1, 0, 0)
    [email] = _emails(f"homework:{key}:")
    assert email["email"] == student.get("/me").json()["email"] and email["student"] == ""
    assert email["link"].endswith(f"/homework/{key}")

    # Nothing isn't homework; a text is, and it can change until the answer.
    [line] = student.get("/me/homework").json()
    assert (line["id"], line["status"]) == (str(key), "todo")
    path = f"/homework/{key}/work"
    assert student.put(path, json={}).json()["reason"] == "homework_empty"
    for text in ("First", "Second"):
        r = student.put(path, json={"text": text, "links": ["https://github.com/x/y"]})
        assert r.status_code == 200, r.text
    assert (r.json()["status"], r.json()["open"]) == ("handed_in", True)

    seen = _works(teacher, str(key))
    [work] = seen["works"]
    assert (work["text"], work["links"], seen["missing"]) == (
        "Second",
        ["https://github.com/x/y"],
        [],
    )

    # The student changes it while the instructor reads: the answer has to wait.
    student.put(path, json={"text": "Third"})
    assert _answer(teacher, work, "accepted").json()["reason"] == "homework_changed"
    [work] = _works(teacher, str(key))["works"]
    # "Again" without a word helps nobody.
    assert _answer(teacher, work, "again").json()["reason"] == "homework_comment"
    assert _answer(teacher, work, "again", "Add a probe").status_code == 200
    mine = student.get(f"/homework/{key}").json()
    assert (mine["status"], mine["comment"], mine["open"]) == ("again", "Add a probe", True)

    # Another try works after the last day too; "accepted" ends it.
    _set(Homework, key, last_day=date.today() - timedelta(days=3))
    assert student.put(path, json={"text": "With a probe"}).json()["status"] == "handed_in"
    [work] = _works(teacher, str(key))["works"]
    r = _answer(teacher, work, "accepted", "Great")
    assert (r.json()["waiting"], r.json()["handed_in"]) == (0, 1)
    assert student.put(path, json={"text": "More"}).json()["reason"] == "homework_accepted"
    answers = _emails(f"homework-answer:{work['id']}:")
    assert [(a["accepted"], a["comment"]) for a in answers] == [
        (False, "Add a probe"),
        (True, "Great"),
    ]


def test_the_last_day(cohort_id: UUID, teacher: Staff, student: TestClient) -> None:
    key = uuid4()
    assert _give(teacher, cohort_id, last_day=_day(-3)).json()["reason"] == "homework_day"
    assert _give(teacher, cohort_id, last_day=_day(500)).json()["reason"] == "homework_day"
    _give(teacher, cohort_id, key)
    _set(Homework, key, last_day=date.today() - timedelta(days=3))
    assert student.get("/me/homework").json()[0]["status"] == "missed"
    r = student.put(f"/homework/{key}/work", json={"text": "Late"})
    assert (r.status_code, r.json()["reason"]) == (409, "homework_closed")
    # Correcting a word keeps the old day; a new day opens it. Neither sends an email.
    assert _give(teacher, cohort_id, key, title="New title", last_day=_day(-3)).status_code == 200
    assert _give(teacher, cohort_id, key).status_code == 200
    assert student.put(f"/homework/{key}/work", json={"text": "Late"}).status_code == 200
    assert len(_emails(f"homework:{key}:")) == 1


def test_files_open_only_after_the_scan(
    cohort_id: UUID, teacher: Staff, student: TestClient
) -> None:
    key = str(uuid4())
    _give(teacher, cohort_id, UUID(key))
    r = _upload(student, key)
    assert r.status_code == 201, r.text
    [file] = r.json()["files"]
    path = f"/homework-files/{file['id']}/download"
    client, headers = teacher
    assert file["status"] == "scanning"
    assert student.get(path).json()["reason"] == "scanning"
    # Each test client is its own app; in real life they share one bucket.
    client.app.state.storage = _storage(student)  # type: ignore[attr-defined]
    _scan(student, file["id"])
    assert "expires_in=300" in student.get(path).json()["url"]
    # The instructor sees it once it is handed in; a file alone is enough.
    assert client.get(path, headers=headers).status_code == 404
    assert student.put(f"/homework/{key}/work", json={}).status_code == 200
    [work] = _works(teacher, key)["works"]
    assert [f["name"] for f in work["files"]] == ["app.yaml"]
    assert client.get(path, headers=headers).status_code == 200
    # The last thing handed in can't be taken off, only replaced.
    r = student.delete(f"/homework-files/{file['id']}")
    assert r.json()["reason"] == "homework_empty"

    # Another file is another version for whoever is reading.
    bad = _upload(student, key, "virus.zip", EICAR).json()["files"][1]
    assert _answer(teacher, work, "accepted").json()["reason"] == "homework_changed"
    _scan(student, bad["id"])
    mine = student.get(f"/homework/{key}").json()["files"]
    assert [f["status"] for f in mine] == ["clean", "refused"]
    assert len(_works(teacher, key)["works"][0]["files"]) == 1
    assert student.get(f"/homework-files/{bad['id']}/download").json()["reason"] == "refused"

    # Replaced after the scan: refused.
    stored = _db(lambda s: s.get(HomeworkFile, UUID(file["id"])))
    _storage(student).put(stored.key, b"something else", "application/octet-stream")
    assert student.get(path).json()["reason"] == "changed"

    # Limits: type, size, somebody else's upload, number.
    base = f"/homework/{key}/files"
    for body, reason in (
        ({"name": "run.exe", "size": 5}, "attachment_type"),
        ({"name": "big.zip", "size": 10_000_001}, "attachment_size"),
    ):
        assert student.post(f"{base}/upload", json=body).json()["reason"] == reason
    assert student.post(base, json={"name": "a.txt", "key": "tenants/x"}).status_code == 400
    for _ in range(3):
        assert _upload(student, key).status_code == 201
    assert _upload(student, key).json()["reason"] == "too_many_attachments"


def test_own_work_and_own_groups_only(
    app_settings: Settings,  # noqa: F811
    cohort_id: UUID,
    teacher: Staff,
    student: TestClient,
) -> None:
    key = str(uuid4())
    _give(teacher, cohort_id, UUID(key))
    [file] = _upload(student, key).json()["files"]
    _scan(student, file["id"])
    student.put(f"/homework/{key}/work", json={"text": "Mine"})
    [work] = _works(teacher, key)["works"]
    download = f"/homework-files/{file['id']}/download"

    # A classmate reads the homework, and nothing of anybody's work.
    mate = _student(app_settings)
    _enroll(mate, cohort_id)
    own = mate.get(f"/homework/{key}").json()
    assert (own["status"], own["text"], own["files"]) == ("todo", "", [])
    assert mate.get(download).status_code == 404
    assert mate.delete(f"/homework-files/{file['id']}").status_code == 404
    assert mate.get(f"/homework/{key}/works").status_code == 403
    assert _answer((mate, {}), work, "accepted").status_code == 403
    assert _give((mate, {}), cohort_id).status_code == 403

    # Strangers and instructors of other groups: it doesn't exist.
    other = _student(app_settings)
    assert other.get(f"/homework/{key}").status_code == 404
    assert other.put(f"/homework/{key}/work", json={"text": "x"}).status_code == 404
    _, headers = _make_instructor(app_settings, other)
    assert other.get(f"/homework/{key}/works", headers=headers).status_code == 404
    assert other.get(download, headers=headers).status_code == 404
    assert other.delete(f"/homework/{key}", headers=headers).status_code == 404
    assert _answer((other, headers), work, "accepted").status_code == 404
    # Nor can homework move to another group by its id.
    other_group = asyncio.run(_make_cohort())[1]
    admin = (other, _admin_headers(app_settings))
    assert _give(admin, other_group, UUID(key)).status_code == 404

    # The instructor doesn't hand in; an admin may do what the instructor does.
    client, staff = teacher
    r = client.put(f"/homework/{key}/work", json={"text": "x"}, headers=staff)
    assert (r.status_code, r.json()["reason"]) == (403, "students_only")
    assert _answer(admin, work, "accepted").status_code == 200

    # Worked on: it stays. Untouched: it can go.
    assert client.delete(f"/homework/{key}", headers=staff).json()["reason"] == "homework_has_work"
    spare = uuid4()
    _give(teacher, cohort_id, spare)
    assert len(client.delete(f"/homework/{spare}", headers=staff).json()) == 1


def test_links_and_limits(cohort_id: UUID, teacher: Staff, student: TestClient) -> None:
    key = uuid4()
    _give(teacher, cohort_id, key)
    for link in ("javascript:alert(1)", "ftp://x/y", "https://a b", "https://"):
        r = student.put(f"/homework/{key}/work", json={"links": [link]})
        assert r.status_code == 422, link
    # Three a day; a draft group has nobody to ask.
    assert [_give(teacher, cohort_id).status_code for _ in range(3)] == [200, 200, 409]
    other = asyncio.run(_make_cohort())[1]
    _set(Cohort, other, status="draft")
    client, _ = teacher
    _assign(other, UUID(client.get("/me").json()["id"]))
    assert _give(teacher, other).json()["reason"] == "group_closed"


def test_a_childs_homework(
    app_settings: Settings,  # noqa: F811
    cohort_id: UUID,
    teacher: Staff,
    make_student: Any,  # noqa: F811
) -> None:
    parent = make_student()
    guardian, child = parent.client, _add_child(parent, full_name="Omar Adel")

    async def enroll(s: Any) -> None:
        s.add(
            Enrollment(
                tenant_id=(await s.get(Cohort, cohort_id)).tenant_id,
                user_id=UUID(child["id"]),
                cohort_id=cohort_id,
                status="active",
            )
        )

    _db(enroll)
    key = uuid4()
    _give(teacher, cohort_id, key)
    # The guardian gets the email, with a link they can open.
    [email] = _emails(f"homework:{key}:")
    assert email["email"] == guardian.get("/me").json()["email"]
    assert email["student"] == child["full_name"]
    assert email["link"].endswith(f"/family/{child['id']}")
    [line] = guardian.get(f"/family/children/{child['id']}/homework").json()
    assert (line["id"], line["status"]) == (str(key), "todo")
    # Reading along isn't handing in, and only for their own child.
    assert guardian.get(f"/homework/{key}").status_code == 404
    stranger = _student(app_settings)
    assert stranger.get(f"/family/children/{child['id']}/homework").status_code == 404


def test_one_email_a_day_for_the_instructor(
    cohort_id: UUID, teacher: Staff, student: TestClient
) -> None:
    teacher_id = teacher[0].get("/me").json()["id"]
    key = uuid4()
    _give(teacher, cohort_id, key)

    def run(day: int, hour: int) -> list[dict[str, Any]]:
        """The task at this hour (UTC) of a far day; the instructor's emails so far."""
        _db(lambda s: waiting.remind(s, datetime(2031, 5, day, hour, tzinfo=UTC)))
        return _emails(f"homework-waiting:{teacher_id}:")

    # Nothing handed in: nothing to say.
    assert run(1, 12) == []
    student.put(f"/homework/{key}/work", json={"text": "Done"})
    # Not at night; then once, however often the task runs; again the next day.
    assert run(1, 3) == []
    assert len(run(1, 12)) == len(run(1, 15)) == 1
    assert len(run(2, 12)) == 2
    [group] = _emails(f"homework-waiting:{teacher_id}:")[0]["groups"]
    assert group["count"] == 1
    # The student left the group: their work waits for nobody.
    me = UUID(student.get("/me").json()["id"])
    _db(
        lambda s: s.execute(
            update(Enrollment).where(Enrollment.user_id == me).values(status="refunded")
        )
    )
    assert len(run(3, 12)) == 2
    assert _works(teacher, str(key))["works"] == []


def test_export_and_erase(cohort_id: UUID, teacher: Staff, student: TestClient) -> None:
    key = str(uuid4())
    _give(teacher, cohort_id, UUID(key))
    [file] = _upload(student, key).json()["files"]
    student.put(f"/homework/{key}/work", json={"text": "Mine"})
    me = UUID(student.get("/me").json()["id"])

    async def both(s: Any) -> tuple[dict[str, Any], int]:
        data = await export_user_data(s, me)
        await erase_user_data(s, me)
        left = 0
        for table in (HomeworkWork, HomeworkFile):
            left += await s.scalar(select(func.count(table.id)).where(table.user_id == me))
        return data, left

    data, left = _db(both)
    assert data["homework"][0]["text"] == "Mine"
    assert data["homework_files"][0]["name"] == file["name"] and left == 0
    # The files go too, by a job.
    [job] = _emails("homework-delete:")[-1:]
    assert job["prefix"].endswith(f"/homework/{me}/")
    # The account itself is untouched here.
    assert _db(lambda s: s.get(User, me)) is not None
