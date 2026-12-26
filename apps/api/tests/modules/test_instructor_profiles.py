"""Public instructor profiles (#466): what shows, what never does, and the photo."""

from collections.abc import Iterator
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.antivirus import EICAR, TestStringScanner
from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.core.queue.models import Job
from edurima.main import create_app
from edurima.modules.auth.models import User
from edurima.modules.auth.tokens import issue_access_token
from edurima.modules.cohorts.models import Cohort, CohortInstructor
from edurima.modules.instructors import photos, service
from edurima.modules.instructors.models import InstructorProfile
from tests.conftest import requires_db
from tests.modules.test_billing import _admin_headers, _db, app_settings  # noqa: F401
from tests.modules.test_community_images import _open, _photo
from tests.modules.test_series_sales import _group, _set_seats

pytestmark = requires_db

TEXT = {
    "name_en": "Mona Adel",
    "name_ar": "منى عادل",
    "headline_en": "Runs clusters for a living",
    "headline_ar": "تشغّل العناقيد كل يوم",
    "bio_en": "Ten years of production systems.\n\nLikes <b>quiet</b> pagers.",
    "bio_ar": "عشر سنوات من تشغيل الأنظمة في بيئات الإنتاج.",
    "links": [{"kind": "github", "url": "https://github.com/mona"}],
}


class Teacher:
    """An instructor's session, and an admin's on the same app."""

    def __init__(self, client: TestClient, settings: Settings) -> None:
        self.client, self.settings = client, settings
        self.id, self.email = uuid4(), f"{uuid4().hex}@example.com"
        self.storage = client.app.state.storage  # type: ignore[attr-defined]

        async def add(s: Any) -> None:
            s.add(
                User(
                    id=self.id,
                    tenant_id=DEFAULT_TENANT_ID,
                    email=self.email,
                    full_name="Private Name",
                    role="instructor",
                    locale="en",
                )
            )

        _db(add)
        self.admin = _admin_headers(settings)

    def headers(self, role: str = "instructor") -> dict[str, str]:
        """A login of this account."""
        token = issue_access_token(
            self.settings,
            user_id=self.id,
            tenant_id=DEFAULT_TENANT_ID,
            role=role,
            session_id=uuid4(),
            mfa=True,
        )
        return {"Authorization": f"Bearer {token}"}

    def call(self, method: str, path: str = "", **body: Any) -> Any:
        """A request to the instructor's own profile."""
        return self.client.request(
            method, f"/instructor/profile{path}", json=body or None, headers=self.headers()
        )

    def write(self, **changes: Any) -> Any:
        """Save the profile."""
        r = self.call("PUT", **(TEXT | changes))
        assert r.status_code == 200, r.text
        return r.json()

    def row(self) -> dict[str, Any]:
        """The profile as admins see it."""
        rows = self.client.get("/admin/instructor-profiles", headers=self.admin).json()
        return next(x for x in rows if x["user_id"] == str(self.id))

    def decide(self, action: str, seen: str | None = None) -> Any:
        """Publish or take down."""
        row = self.row()
        return self.client.post(
            f"/admin/instructor-profiles/{row['id']}/{action}",
            json={"seen": seen or row["version"]},
            headers=self.admin,
        )

    def page(self) -> Any:
        """What a visitor gets."""
        return self.client.get(f"/catalog/instructors/{self.row()['slug']}")

    def upload(self, data: bytes) -> None:
        """Send a photo and let the worker look at it."""
        r = self.call("POST", "/photo", content_type="image/jpeg", size=len(data))
        assert r.status_code == 201, r.text
        row = self.stored()
        assert row.photo_id is not None
        self.storage.put(photos.source_key(row, row.photo_id), data, "image/jpeg")
        assert self.call("POST", "/photo/uploaded").json()["photo_status"] == "processing"

    def scan(self) -> str:
        """Run the job; returns what became of the photo."""
        row = self.stored()

        async def run(s: Any) -> None:
            await photos.process(
                s, self.storage, TestStringScanner(), self.settings, row.id, row.photo_id
            )

        _db(run)
        return str(self.stored().photo_status)

    def stored(self) -> InstructorProfile:
        """The row."""
        found: InstructorProfile = _db(lambda s: service.own(s, self.id))
        return found


@pytest.fixture
def teacher(app_settings: Settings) -> Iterator[Teacher]:  # noqa: F811
    """An instructor without a profile."""
    with TestClient(create_app(app_settings)) as client:
        yield Teacher(client, app_settings)


def _teaches(teacher: Teacher, cohort_id: UUID) -> None:
    """Assign the instructor to a group."""

    async def assign(s: Any) -> None:
        s.add(
            CohortInstructor(tenant_id=DEFAULT_TENANT_ID, cohort_id=cohort_id, user_id=teacher.id)
        )

    _db(assign)


def test_nothing_shows_before_an_admin_has_read_it(teacher: Teacher) -> None:
    cohort_id, _ = _group()
    _teaches(teacher, cohort_id)
    slug = _db(lambda s: s.scalar(select(Cohort.slug).where(Cohort.id == cohort_id)))
    group = f"/catalog/cohorts/{slug}/instructors"
    assert teacher.call("GET").status_code == 404

    mine = teacher.write()
    assert (mine["waiting"], mine["published"]) == (True, False)
    assert mine["slug"].startswith("mona-adel-")
    assert teacher.page().status_code == 404 and teacher.client.get(group).json() == []

    assert teacher.decide("publish").status_code == 204
    page = teacher.page().json()
    assert page["bio_en"] == TEXT["bio_en"] and page["links"] == TEXT["links"]
    assert [g["slug"] for g in page["groups"]] == [slug]
    assert [x["slug"] for x in teacher.client.get(group).json()] == [mine["slug"]]
    assert mine["slug"] in {x["slug"] for x in teacher.client.get("/catalog/instructors").json()}
    # The account stays private.
    for text in (teacher.page().text, teacher.client.get(group).text):
        assert str(teacher.id) not in text and teacher.email not in text
        assert "Private Name" not in text

    # A change waits; visitors keep what was read. The address stays.
    changed = teacher.write(name_en="Mona A. Adel")
    assert changed["waiting"] and changed["slug"] == mine["slug"]
    assert teacher.page().json()["name_en"] == "Mona Adel"
    assert teacher.row()["shown"]["name_en"] == "Mona Adel"
    # Saving the same words again is no change.
    teacher.decide("publish")
    assert teacher.write(name_en="Mona A. Adel")["waiting"] is False

    # A group that left the catalog isn't listed.
    _set_seats(cohort_id, 0, "completed")
    assert teacher.page().json()["groups"] == []
    assert teacher.client.get(group).status_code == 404


def test_an_admin_publishes_only_what_they_read(teacher: Teacher) -> None:
    teacher.write()
    seen = teacher.row()["version"]
    teacher.write(headline_en="Something else entirely")
    assert teacher.decide("publish", seen).json()["reason"] == "profile_changed"
    assert teacher.page().status_code == 404


@pytest.mark.parametrize("who", ["instructor", "admin", "suspended", "student"])
def test_it_is_gone_at_once(teacher: Teacher, who: str) -> None:
    teacher.write()
    teacher.decide("publish")
    assert teacher.page().status_code == 200
    if who == "instructor":
        assert teacher.call("DELETE", "/published").json()["published"] is False
    elif who == "admin":
        assert teacher.decide("take-down").status_code == 204
    else:
        change = {"is_active": False} if who == "suspended" else {"role": "student"}
        _db(lambda s: s.execute(update(User).where(User.id == teacher.id).values(**change)))
    assert teacher.page().status_code == 404
    # The words are kept, and nobody has to read them again until they change.
    row = teacher.row()
    assert row["text"]["name_en"] == "Mona Adel" and row["waiting"] is False


def test_the_photo(teacher: Teacher) -> None:
    assert teacher.call("POST", "/photo", content_type="image/jpeg", size=9).status_code == 404
    teacher.write()
    assert teacher.call("POST", "/photo/uploaded").json()["reason"] == "image_missing"
    data = _photo(1600, 1200)
    teacher.upload(data)
    # Neither shown nor publishable before the check.
    assert teacher.call("GET").json()["photo_url"] == ""
    assert teacher.decide("publish").json()["reason"] == "photo_checking"
    assert teacher.scan() == "ready"
    first = teacher.stored()
    assert first.photo_id is not None
    clean = teacher.storage.contents[photos.clean_key(first, first.photo_id)]
    assert b"SecretCamera" not in clean and _open(clean).width == photos.MAX_SIDE
    teacher.decide("publish")
    url = teacher.page().json()["photo_url"]
    assert str(first.photo_id) in url and str(teacher.id) not in url

    # A new one waits, the old one stays until then, and is deleted after.
    teacher.upload(_photo())
    assert teacher.page().json()["photo_url"].split("?")[0] == url.split("?")[0]
    assert teacher.scan() == "ready" and teacher.row()["waiting"]
    teacher.decide("publish")
    assert str(first.photo_id) not in teacher.page().json()["photo_url"]
    assert _deleted(photos.folder(first, first.photo_id)) == 2

    # Taken out of the profile: visitors see that after the next publication.
    assert teacher.call("DELETE", "/photo").json()["waiting"]
    assert teacher.page().json()["photo_url"]
    teacher.decide("publish")
    assert teacher.page().json()["photo_url"] == ""


def _deleted(prefix: str) -> int:
    """How often the deletion of a folder is queued."""
    query = select(Job.id).where(
        Job.kind == photos.DELETE_JOB, Job.payload["prefix"].astext == prefix
    )
    return len(list(_db(lambda s: s.scalars(query))))


@pytest.mark.parametrize("data", [EICAR, _photo()[:600], b"<svg onload=alert(1)>"])
def test_a_bad_photo_is_refused(teacher: Teacher, data: bytes) -> None:
    teacher.write()
    # A virus inside a real image.
    teacher.upload(_photo() + data if data == EICAR else data)
    assert teacher.scan() == "rejected"
    assert teacher.call("GET").json()["photo_url"] == ""
    # The words can go out without it.
    assert teacher.decide("publish").status_code == 204
    assert teacher.page().json()["photo_url"] == ""


@pytest.mark.parametrize(
    "change",
    [
        {"links": [{"kind": "website", "url": "javascript:alert(1)"}]},
        {"links": [{"kind": "website", "url": "http://example.com"}]},
        {"links": [{"kind": "linkedin", "url": "https://linkedin.com.evil.example/in/x"}]},
        {"links": [{"kind": "github", "url": "https://github.com@evil.example/"}]},
        {"links": [{"kind": "website", "url": "https://localhost/"}]},
        {"links": [TEXT["links"][0]] * 5},  # type: ignore[index]
        {"name_en": " "},
        {"name_ar": "<script>"},
        {"bio_en": "x" * 3001},
    ],
)
def test_what_is_refused(teacher: Teacher, change: dict[str, Any]) -> None:
    assert teacher.call("PUT", **(TEXT | change)).status_code == 422


def test_who_may_do_what(teacher: Teacher) -> None:
    teacher.write()
    row, client = teacher.row(), teacher.client
    student, base = teacher.headers("student"), f"/admin/instructor-profiles/{row['id']}"
    for method, path, headers in (
        ("GET", "/instructor/profile", student),
        ("PUT", "/instructor/profile", student),
        ("GET", "/admin/instructor-profiles", teacher.headers()),
        ("POST", f"{base}/publish", teacher.headers()),
        ("POST", f"{base}/take-down", teacher.headers()),
    ):
        assert client.request(method, path, json=TEXT, headers=headers).status_code == 403, path
    assert client.get("/instructor/profile").status_code == 401


def test_the_account_takes_the_profile_with_it(teacher: Teacher) -> None:
    teacher.write()
    folder = photos.folder(teacher.stored())
    exported = _db(lambda s: export_user_data(s, teacher.id))
    assert exported["instructor_profile"][0]["draft"]["name_en"] == "Mona Adel"
    _db(lambda s: erase_user_data(s, teacher.id))
    assert teacher.stored() is None and _deleted(folder) == 2


def test_two_people_with_one_name(teacher: Teacher) -> None:
    other = Teacher(teacher.client, teacher.settings)
    assert teacher.write()["slug"] != other.write()["slug"]
    arabic = Teacher(teacher.client, teacher.settings)
    assert arabic.write(name_en="منى عادل")["slug"].startswith("instructor-")
