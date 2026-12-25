"""Community (#356): who sees what, writing, answers, moderation, privacy."""

import asyncio
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.ids import new_id
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.main import create_app
from edurima.modules.admin.models import AuditEntry
from edurima.modules.auth.models import User
from edurima.modules.auth.tokens import issue_access_token
from edurima.modules.catalog.models import Course
from edurima.modules.cohorts.models import Cohort, CohortInstructor
from edurima.modules.community.models import CommunityPost
from edurima.modules.community.service import MAX_PINNED
from edurima.modules.community.spaces import DEFAULT_SPACES, create_default_spaces
from edurima.modules.learning.service import grant_cohort_access, grant_course_access
from tests.conftest import requires_db
from tests.modules.test_billing import _db, app_settings  # noqa: F401
from tests.modules.test_catalog_and_seats import _ensure_default_tenant, _make_cohort

pytestmark = requires_db

Make = Callable[..., TestClient]


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    """Every test starts with a tenant and an empty community."""
    asyncio.run(_ensure_default_tenant())
    for table in (
        "community_notices",
        "community_preferences",
        "community_reports",
        "community_suspensions",
        "community_images",
        "community_likes",
        "community_comments",
        "community_posts",
        "community_spaces",
    ):
        _db(lambda s, t=table: s.execute(text(f"DELETE FROM {t}")))  # noqa: S608
    yield


@pytest.fixture
def make(app_settings: Settings) -> Iterator[Make]:  # noqa: F811
    """Builds logged-in clients: ``make("Mona Adel", role="student")``."""
    clients: list[TestClient] = []

    def build(name: str = "Mona Adel", role: str = "student") -> TestClient:
        user_id = new_id()

        async def add(session: Any) -> None:
            session.add(
                User(
                    id=user_id,
                    tenant_id=DEFAULT_TENANT_ID,
                    email=f"{user_id.hex}@example.com",
                    full_name=name,
                    role=role,
                    locale="en",
                )
            )

        _db(add)
        token = issue_access_token(
            app_settings,
            user_id=user_id,
            tenant_id=DEFAULT_TENANT_ID,
            role=role,
            session_id=uuid4(),
            mfa=role != "student",
        )
        client = TestClient(create_app(app_settings), headers={"Authorization": f"Bearer {token}"})
        client.__enter__()
        client.user_id = user_id  # type: ignore[attr-defined]
        clients.append(client)
        return client

    yield build
    for client in clients:
        client.__exit__(None, None, None)


def _cohort() -> tuple[UUID, UUID]:
    """A new live course: its cohort's and its own id."""
    _, cohort_id = asyncio.run(_make_cohort())
    course_id = _db(lambda s: s.scalar(select(Cohort.course_id).where(Cohort.id == cohort_id)))
    return cohort_id, course_id


def _id(client: TestClient) -> UUID:
    """The account behind a client."""
    return client.user_id  # type: ignore[attr-defined,no-any-return]


def _space(admin: TestClient, **values: Any) -> str:
    """A space made by the admin; returns its id."""
    body = {"slug": f"s-{uuid4().hex[:8]}", "title_en": "Talk", "title_ar": "نقاش", **values}
    r = admin.post("/admin/community/spaces", json=body)
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def _post(client: TestClient, space_id: str, **values: Any) -> str:
    """A question by this member; returns its id."""
    body = {"space_id": space_id, "kind": "question", "title": "Why does it fail?", "body": "Help"}
    r = client.post("/community/posts", json=body | values)
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def _comment(client: TestClient, post_id: str, body: str = "Try this", **values: Any) -> str:
    """A comment; returns its id."""
    r = client.post(f"/community/posts/{post_id}/comments", json={"body": body, **values})
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def _read(client: TestClient, post_id: str) -> dict[str, Any]:
    """The post page."""
    r = client.get(f"/community/posts/{post_id}")
    assert r.status_code == 200, r.text
    return dict(r.json())


# --- Who sees what ---------------------------------------------------------------------------
def test_a_course_space_does_not_exist_for_outsiders(make: Make) -> None:
    admin, member, outsider = make("Admin", "admin"), make(), make("Omar Ali")
    cohort_id, course_id = _cohort()
    space = _space(admin, course_id=str(course_id))
    _db(
        lambda s: grant_cohort_access(
            s, user_id=_id(member), cohort_id=cohort_id, source="manual", order_id=None
        )
    )
    post = _post(member, space, title="Private question")
    comment = _comment(member, post)

    assert [s["id"] for s in member.get("/community/spaces").json()] == [space]
    assert outsider.get("/community/spaces").json() == []
    assert outsider.get("/community/posts").json()["items"] == []
    assert outsider.get("/community/posts", params={"q": "private"}).json()["items"] == []
    new = {"space_id": space, "kind": "question", "title": "Hello there", "body": "x"}
    # Every route answers as if nothing were there.
    for method, url, body in (
        ("GET", f"/community/posts?space_id={space}", None),
        ("GET", f"/community/posts/{post}", None),
        ("POST", "/community/posts", new),
        ("PUT", f"/community/posts/{post}", {"title": "Changed title", "body": "x"}),
        ("DELETE", f"/community/posts/{post}", None),
        ("POST", f"/community/posts/{post}/comments", {"body": "x"}),
        ("PUT", f"/community/posts/{post}/answer", {"comment_id": comment}),
        ("PATCH", f"/community/posts/{post}/flags", {"pinned": True}),
        ("PUT", f"/community/posts/{post}/like", None),
        ("PUT", f"/community/comments/{comment}", {"body": "x"}),
        ("DELETE", f"/community/comments/{comment}", None),
        ("PUT", f"/community/comments/{comment}/like", None),
    ):  # fmt: skip
        assert outsider.request(method, url, json=body).status_code == 404, (method, url)
    # Nobody without an account sees anything.
    outsider.headers.pop("Authorization")
    assert outsider.get("/community/posts").status_code == 401


def test_recorded_course_and_cancelled_enrollment(make: Make) -> None:
    admin, member = make("Admin", "admin"), make()

    async def recorded(session: Any) -> UUID:
        course = Course(
            id=new_id(), tenant_id=DEFAULT_TENANT_ID, slug=f"r-{uuid4().hex[:8]}", kind="recorded",
            status="published", title_en="R", title_ar="R", teaching_language="ar",
            price_egp_minor=1, price_usd_minor=1,
        )  # fmt: skip
        session.add(course)
        await session.flush()
        await grant_course_access(
            session, user_id=_id(member), course_id=course.id, source="manual", order_id=None
        )
        return course.id

    course_id = _db(recorded)
    space = _space(admin, course_id=str(course_id))
    post = _post(member, space)
    # A refund closes the space at once, also for what they wrote.
    _db(
        lambda s: s.execute(
            text("UPDATE enrollments SET status = 'cancelled' WHERE user_id = :u"),
            {"u": _id(member)},
        )
    )
    assert member.get("/community/spaces").json() == []
    assert member.get(f"/community/posts/{post}").status_code == 404


def test_instructors_moderate_only_their_own_course(make: Make) -> None:
    admin, teacher, member = make("Admin", "admin"), make("Sara Nabil", "instructor"), make()
    cohort_id, course_id = _cohort()
    general, course = _space(admin), _space(admin, course_id=str(course_id))
    _db(
        lambda s: s.execute(
            CohortInstructor.__table__.insert().values(
                id=new_id(), tenant_id=DEFAULT_TENANT_ID, cohort_id=cohort_id, user_id=_id(teacher)
            )
        )
    )
    _db(
        lambda s: grant_cohort_access(
            s, user_id=_id(member), cohort_id=cohort_id, source="manual", order_id=None
        )
    )
    inside, outside = _post(member, course), _post(member, general)
    assert _read(teacher, inside)["can_moderate"] is True
    assert _read(teacher, outside)["can_moderate"] is False
    assert teacher.delete(f"/community/posts/{outside}").status_code == 403
    r = teacher.patch(f"/community/posts/{outside}/flags", json={"locked": True})
    assert r.status_code == 403
    assert teacher.delete(f"/community/posts/{inside}").status_code == 204


def test_names_are_short_and_contacts_never_leak(make: Make) -> None:
    admin, member = make("Edurima Team", "admin"), make("Mona Adel Hassan")
    post = _post(member, _space(admin))
    _comment(admin, post)
    page = member.get(f"/community/posts/{post}")
    assert page.json()["author"] == {"name": "Mona H.", "staff": False}
    assert (page.json()["mine"], page.json()["comments"][0]["mine"]) == (True, False)
    assert page.json()["comments"][0]["author"] == {"name": "Edurima Team", "staff": True}
    assert "example.com" not in page.text and "Hassan" not in page.text
    assert str(_id(member)) not in page.text


# --- Feed ------------------------------------------------------------------------------------
def test_feed_order_pages_filters_and_search(make: Make) -> None:
    admin, member, other = make("Admin", "admin"), make(), make("Omar Ali")
    space = _space(admin)
    posts = [_post(member, space, title=f"Post number {n}") for n in range(5)]
    _comment(other, posts[0])  # activity lifts the oldest post to the top

    # Two per page: everything once, latest activity first.
    seen: list[str] = []
    cursor: str | None = None
    while True:
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = member.get("/community/posts", params=params).json()
        seen += [p["id"] for p in page["items"]]
        if (cursor := page["next_cursor"]) is None:
            break
    assert seen == [posts[0], posts[4], posts[3], posts[2], posts[1]]

    # Filters.
    talk = _post(other, space, kind="discussion", title="مرحبا بالجميع", body="أتعلم كوبرنيتس")

    def ids(**params: str) -> list[str]:
        """The posts for these filters."""
        return [p["id"] for p in member.get("/community/posts", params=params).json()["items"]]

    assert talk not in ids(view="unanswered") and len(ids(view="unanswered")) == 5
    assert talk not in ids(view="mine") and len(ids(view="mine")) == 5
    assert ids(q="كوبرنيتس") == [talk]
    assert ids(q='number "3') == [posts[3]]  # an open quote is not an error
    for bad in ("abc", "%%%", "MjAyNi0wMS0wMXxhYmM"):
        assert member.get("/community/posts", params={"cursor": bad}).status_code == 400


def test_pins_lead_the_space_and_are_limited(make: Make) -> None:
    admin, member = make("Admin", "admin"), make()
    space = _space(admin)
    posts = [_post(member, space, title=f"Post number {n}") for n in range(MAX_PINNED + 1)]

    def pin(post: str) -> int:
        """Pin one; returns the status."""
        return admin.patch(f"/community/posts/{post}/flags", json={"pinned": True}).status_code

    r = member.patch(f"/community/posts/{posts[0]}/flags", json={"pinned": True})
    assert r.status_code == 403
    assert [pin(p) for p in posts[:MAX_PINNED]] == [204] * MAX_PINNED
    assert pin(posts[0]) == 204  # again: fine
    assert pin(posts[-1]) == 409
    page = member.get("/community/posts", params={"space_id": space}).json()
    assert len(page["pinned"]) == MAX_PINNED
    assert [p["id"] for p in page["items"]] == [posts[-1]]


def test_only_staff_write_announcements(make: Make) -> None:
    admin, member = make("Admin", "admin"), make()
    space = _space(admin, staff_posts_only=True)
    assert member.get("/community/spaces").json()[0]["can_post"] is False
    body = {"space_id": space, "kind": "discussion", "title": "Not allowed", "body": "x"}
    assert member.post("/community/posts", json=body).json()["reason"] == "staff_posts_only"
    _comment(member, _post(admin, space))  # comments are open


# --- Writing ---------------------------------------------------------------------------------
def test_only_the_author_edits_and_locked_posts_rest(make: Make) -> None:
    admin, member, other = make("Admin", "admin"), make(), make("Omar Ali")
    post = _post(member, _space(admin))
    comment = _comment(other, post)
    edit = {"title": "Better title", "body": "More details"}
    for stranger in (other, admin):
        assert stranger.put(f"/community/posts/{post}", json=edit).status_code == 403
    assert member.put(f"/community/posts/{post}", json=edit).status_code == 204
    assert member.put(f"/community/comments/{comment}", json={"body": "x"}).status_code == 403
    assert other.put(f"/community/comments/{comment}", json={"body": "Fixed"}).status_code == 204
    page = _read(member, post)
    assert page["title"] == "Better title" and page["edited_at"]
    assert page["comments"][0]["body"] == "Fixed" and page["comments"][0]["edited_at"]

    admin.patch(f"/community/posts/{post}/flags", json={"locked": True})
    r = other.post(f"/community/posts/{post}/comments", json={"body": "x"})
    assert (r.status_code, r.json()["code"]) == (409, "post_locked")
    assert member.put(f"/community/posts/{post}", json=edit).status_code == 409
    assert _read(member, post)["can_edit"] is False


def test_texts_are_checked(make: Make) -> None:
    admin, member = make("Admin", "admin"), make()
    space = _space(admin)
    for wrong in ({"title": "    a    "}, {"body": "   "}, {"kind": "poll"}, {"title": "x" * 151}):
        body = {"space_id": space, "kind": "question", "title": "A fine title", "body": "x"}
        assert member.post("/community/posts", json=body | wrong).status_code == 422, wrong


def test_few_links_without_a_course(make: Make) -> None:
    admin, member = make("Admin", "admin"), make()
    space = _space(admin)
    links = "https://a.example WWW.b.example http://c.example"
    body = {"space_id": space, "kind": "discussion", "title": "Look at this", "body": links}
    assert member.post("/community/posts", json=body).json()["reason"] == "too_many_links"
    post = _post(member, space, body="https://a.example www.b.example")
    edit = {"title": "Look at this", "body": links}
    assert member.put(f"/community/posts/{post}", json=edit).status_code == 400
    r = member.post(f"/community/posts/{post}/comments", json={"body": links})
    assert r.status_code == 400
    # Students of any course, and staff, are trusted.
    cohort_id, _ = _cohort()
    _db(
        lambda s: grant_cohort_access(
            s, user_id=_id(member), cohort_id=cohort_id, source="manual", order_id=None
        )
    )
    _comment(member, post, links)
    _comment(admin, post, links)


def test_removing_comments_keeps_replies_and_counts(make: Make) -> None:
    admin, member, other = make("Admin", "admin"), make(), make("Omar Ali")
    post = _post(member, _space(admin))
    top = _comment(other, post, "Top")
    reply = _comment(member, post, "Reply", parent_id=top)
    nested = _comment(other, post, "Reply to the reply", parent_id=reply)
    page = _read(member, post)
    parents = {c["id"]: c["parent_id"] for c in page["comments"]}
    assert parents == {top: None, reply: top, nested: top}

    assert member.delete(f"/community/comments/{top}").status_code == 403
    assert other.delete(f"/community/comments/{top}").status_code == 204
    assert other.delete(f"/community/comments/{top}").status_code == 404
    page = _read(member, post)
    gone = page["comments"][0]
    assert (gone["removed"], gone["body"], gone["author"]) == (True, "", None)
    assert page["comment_count"] == 2
    # Nothing under it any more: its place goes too.
    other.delete(f"/community/comments/{nested}")
    member.delete(f"/community/comments/{reply}")
    assert _read(member, post)["comments"] == []
    r = member.post(f"/community/posts/{post}/comments", json={"body": "x", "parent_id": top})
    assert r.status_code == 404


def test_one_accepted_answer(make: Make) -> None:
    admin, asker, helper = make("Admin", "admin"), make(), make("Omar Ali")
    space = _space(admin)
    post = _post(asker, space)
    first, second = _comment(helper, post), _comment(helper, post, "Or this")

    def accept(client: TestClient, comment: str | None, target: str = post) -> int:
        """Accept a comment; returns the status."""
        url = f"/community/posts/{target}/answer"
        return client.put(url, json={"comment_id": comment}).status_code

    assert accept(helper, first) == 403
    assert (accept(asker, first), accept(asker, second)) == (204, 204)
    page = _read(asker, post)
    assert [c["id"] for c in page["comments"] if c["is_answer"]] == [second] and page["answered"]
    # A comment of another post, and a post that is not a question.
    other_post = _post(asker, space)
    assert accept(asker, second, other_post) == 404
    talk = _post(asker, space, kind="discussion")
    assert accept(asker, _comment(helper, talk), talk) == 400
    # Removing the answer reopens the question.
    helper.delete(f"/community/comments/{second}")
    assert _read(asker, post)["answered"] is False


def test_likes_count_once_even_in_parallel(make: Make) -> None:
    admin, member = make("Admin", "admin"), make()
    post = _post(admin, _space(admin))
    comment = _comment(admin, post)
    for url in (f"/community/posts/{post}/like", f"/community/comments/{comment}/like"):
        with ThreadPoolExecutor(4) as pool:
            codes = list(pool.map(lambda _, u=url: member.put(u).status_code, range(4)))
        assert codes == [200] * 4
        assert member.put(url).json()["like_count"] == 1
        assert admin.put(url).json()["like_count"] == 2
        assert member.delete(url).json()["like_count"] == 1
        assert member.delete(url).json()["like_count"] == 1
    page = _read(admin, post)
    assert page["liked"] and page["comments"][0]["liked"] and _read(member, post)["liked"] is False


def test_staff_removals_are_audited_own_ones_are_not(make: Make) -> None:
    admin, member = make("Admin", "admin"), make()
    space = _space(admin)
    mine, theirs = _post(member, space), _post(member, space, title="Buy my watches")
    member.delete(f"/community/posts/{mine}")
    admin.delete(f"/community/posts/{theirs}")

    def audited(post: str) -> int:
        """Audit entries about this post."""
        return _db(  # type: ignore[no-any-return]
            lambda s: s.scalar(
                select(func.count())
                .select_from(AuditEntry)
                .where(
                    AuditEntry.target_id == UUID(post),
                    AuditEntry.action == "community.post_remove",
                )
            )
        )

    assert (audited(mine), audited(theirs)) == (0, 1)
    assert member.get(f"/community/posts/{theirs}").status_code == 404
    assert member.get("/community/posts").json()["items"] == []


def test_floods_are_slowed_down(make: Make) -> None:
    admin, member = make("Admin", "admin"), make()
    space = _space(admin)
    for _ in range(10):
        _post(member, space)
    body = {"space_id": space, "kind": "question", "title": "One too many", "body": "x"}
    assert member.post("/community/posts", json=body).status_code == 429


# --- Privacy ---------------------------------------------------------------------------------
def test_export_and_erasure(make: Make) -> None:
    admin, member, other = make("Admin", "admin"), make(), make("Omar Ali")
    space = _space(admin)
    own = _post(member, space, body="my secret")
    others = _post(other, space)
    answer = _comment(member, others, "my secret answer")
    _comment(other, others, "Thanks", parent_id=answer)
    other.put(f"/community/posts/{others}/answer", json={"comment_id": answer})
    member.put(f"/community/posts/{others}/like")

    data = _db(lambda s: export_user_data(s, _id(member)))
    assert data["community_posts"][0]["body"] == "my secret"
    assert data["community_comments"][0]["body"] == "my secret answer"
    assert data["community_likes"][0]["post_id"] == others

    _db(lambda s: erase_user_data(s, _id(member)))
    assert other.get(f"/community/posts/{own}").status_code == 404
    page = other.get(f"/community/posts/{others}")
    assert "secret" not in page.text
    seen = page.json()
    assert (seen["like_count"], seen["comment_count"], seen["answered"]) == (0, 1, False)
    left = _db(
        lambda s: s.scalar(
            select(func.count()).select_from(CommunityPost).where(CommunityPost.body != "")
        )
    )
    assert left == 1  # only the other member's


# --- Admin -----------------------------------------------------------------------------------
def test_admin_manages_spaces(make: Make) -> None:
    admin, member = make("Admin", "admin"), make()
    assert member.get("/admin/community/spaces").status_code == 403
    space = _space(admin, slug="general")
    post = _post(member, space)
    body = {"slug": "general", "title_en": "Again", "title_ar": "مكرر"}
    assert admin.post("/admin/community/spaces", json=body).json()["reason"] == "slug_taken"
    _, course_id = _cohort()
    _space(admin, course_id=str(course_id))
    twice = body | {"slug": "other", "course_id": str(course_id)}
    assert admin.post("/admin/community/spaces", json=twice).json()["reason"] == "course_has_space"
    unknown = body | {"slug": "third", "course_id": str(uuid4())}
    assert admin.post("/admin/community/spaces", json=unknown).status_code == 404

    # Closing hides it from members; the admin still reads it, and nobody writes.
    url = f"/admin/community/spaces/{space}"
    assert admin.patch(url, json={"archived": True}).status_code == 204
    assert member.get(f"/community/posts/{post}").status_code == 404
    assert _read(admin, post)["id"] == post
    new = {"space_id": space, "kind": "question", "title": "Still open?", "body": "x"}
    assert admin.post("/community/posts", json=new).json()["reason"] == "space_closed"
    row = next(s for s in admin.get("/admin/community/spaces").json() if s["id"] == space)
    assert (row["archived"], row["post_count"]) == (True, 1)


def test_default_spaces_once(make: Make) -> None:
    make()  # the tenant exists
    assert _db(create_default_spaces) == len(DEFAULT_SPACES)
    assert _db(create_default_spaces) == 0
