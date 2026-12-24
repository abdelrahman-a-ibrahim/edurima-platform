"""Reports, the admin's queue and suspensions in the community (#358)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from edurima.core.config import DEFAULT_TENANT_ID
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.modules.admin.models import AuditEntry
from edurima.modules.cohorts.models import CohortInstructor
from edurima.modules.community.models import CommunityPost, CommunityReport, CommunitySuspension
from tests.conftest import requires_db
from tests.modules.test_billing import _db, app_settings  # noqa: F401
from tests.modules.test_community import (  # noqa: F401
    Make,
    _clean,
    _cohort,
    _comment,
    _id,
    _post,
    _read,
    _space,
    make,
)

pytestmark = requires_db


def _report(client: TestClient, **target: str) -> int:
    """Report something as spam; returns the status."""
    r = client.post("/community/reports", json={"reason": "spam", "note": "Look", **target})
    return r.status_code


def _audited(action: str) -> int:
    """How often this action is in the audit log."""
    return _db(  # type: ignore[no-any-return]
        lambda s: s.scalar(
            select(func.count()).select_from(AuditEntry).where(AuditEntry.action == action)
        )
    )


def test_three_different_members_hide_a_post(make: Make) -> None:  # noqa: F811
    admin, author, reader = make("Admin", "admin"), make("Omar Ali"), make()
    space = _space(admin)
    post = _post(author, space, title="Buy my watches")
    reporters = [make(f"Member {n}") for n in range(3)]
    # Repeating a report does not count twice.
    assert [_report(reporters[0], post_id=post) for _ in range(4)] == [204] * 4
    assert _report(reporters[1], post_id=post) == 204
    assert _read(reader, post)["hidden"] is False
    assert _report(reporters[2], post_id=post) == 204

    # Gone for members on every route, marked for its author and the admin.
    assert reader.get(f"/community/posts/{post}").status_code == 404
    assert reader.get("/community/posts").json()["items"] == []
    assert reader.get("/community/posts", params={"q": "watches"}).json()["items"] == []
    assert reader.put(f"/community/posts/{post}/like").status_code == 404
    assert reader.post(f"/community/posts/{post}/comments", json={"body": "x"}).status_code == 404
    assert _read(author, post)["hidden"] is True and _read(admin, post)["hidden"] is True

    queue = admin.get("/admin/community/reports").json()
    assert [(q["post_id"], q["hidden"], len(q["reports"])) for q in queue] == [(post, True, 3)]
    assert queue[0]["author_name"] == "Omar Ali"
    assert queue[0]["reports"][0]["reporter_name"] == "Member 0"

    # Kept: shown again, and the same three can't hide it a second time.
    kept = _audited("community.report_keep")
    body = {"post_id": post, "keep": True}
    assert admin.post("/admin/community/reports/decide", json=body).status_code == 204
    assert _audited("community.report_keep") == kept + 1
    assert [_report(r, post_id=post) for r in reporters] == [204] * 3
    assert _read(reader, post)["hidden"] is False
    assert admin.get("/admin/community/reports").json() == []


def test_a_hidden_comment_keeps_only_its_place(make: Make) -> None:  # noqa: F811
    admin, author, reader = make("Admin", "admin"), make("Omar Ali"), make()
    post = _post(reader, _space(admin))
    comment = _comment(author, post, "Rude words")
    _comment(reader, post, "Please stop", parent_id=comment)
    for n in range(3):
        _report(make(f"Member {n}"), comment_id=comment)

    page = reader.get(f"/community/posts/{post}")
    seen = page.json()["comments"][0]
    assert (seen["hidden"], seen["body"], seen["author"]) == (True, "", None)
    assert "Rude words" not in page.text
    reply = {"body": "x", "parent_id": comment}
    assert reader.post(f"/community/posts/{post}/comments", json=reply).status_code == 404
    assert reader.put(f"/community/comments/{comment}/like").status_code == 404
    assert _read(author, post)["comments"][0]["body"] == "Rude words"

    taken = _audited("community.comment_remove")
    body = {"comment_id": comment, "keep": False}
    assert admin.post("/admin/community/reports/decide", json=body).status_code == 204
    assert _audited("community.comment_remove") == taken + 1
    assert _read(reader, post)["comments"][0]["removed"] is True
    assert admin.get("/admin/community/reports").json() == []
    assert admin.post("/admin/community/reports/decide", json=body).status_code == 404


def test_staff_posts_are_reported_but_never_hidden(make: Make) -> None:  # noqa: F811
    admin, reader = make("Admin", "admin"), make()
    post = _post(admin, _space(admin))
    for n in range(4):
        _report(make(f"Member {n}"), post_id=post)
    assert _read(reader, post)["hidden"] is False
    assert len(admin.get("/admin/community/reports").json()[0]["reports"]) == 4


def test_what_can_be_reported(make: Make) -> None:  # noqa: F811
    admin, member, outsider = make("Admin", "admin"), make(), make("Omar Ali")
    _, course_id = _cohort()
    post = _post(admin, _space(admin, course_id=str(course_id)))
    own = _post(member, _space(admin))
    assert _report(outsider, post_id=post) == 404  # not theirs to see
    assert _report(member, post_id=own) == 400
    assert _report(member, post_id=str(uuid4())) == 404
    assert _report(member) == 400
    assert _report(member, post_id=own, comment_id=str(uuid4())) == 400
    # The queue and decisions are for admins.
    for client in (member, make("Sara", "instructor")):
        assert client.get("/admin/community/reports").status_code == 403
        body = {"post_id": own, "keep": False}
        assert client.post("/admin/community/reports/decide", json=body).status_code == 403


def test_instructors_see_hidden_posts_of_their_course_only(make: Make) -> None:  # noqa: F811
    admin, teacher, author = make("Admin", "admin"), make("Sara", "instructor"), make("Omar Ali")
    cohort_id, course_id = _cohort()
    general = _space(admin)
    course = _space(admin, course_id=str(course_id))
    _db(
        lambda s: s.execute(
            CohortInstructor.__table__.insert().values(
                id=uuid4(),
                tenant_id=DEFAULT_TENANT_ID,
                cohort_id=cohort_id,
                user_id=_id(teacher),
            )
        )
    )
    inside, outside = _post(admin, course), _post(author, general)
    _db(lambda s: s.execute(update(CommunityPost).values(hidden_at=func.now())))
    assert teacher.get(f"/community/posts/{inside}").status_code == 200
    assert teacher.get(f"/community/posts/{outside}").status_code == 404
    assert [p["id"] for p in teacher.get("/community/posts").json()["items"]] == [inside]


def test_a_suspended_member_reads_but_does_not_write(make: Make) -> None:  # noqa: F811
    admin, member, other = make("Admin", "admin"), make("Mona Adel"), make("Omar Ali")
    space = _space(admin)
    own, theirs = _post(member, space), _post(other, space)
    comment = _comment(member, theirs)
    member.put(f"/community/posts/{theirs}/like")
    url = f"/admin/community/members/{_id(member)}/suspension"
    set_before = _audited("community.suspend")
    assert member.put(url, json={"days": 7}).status_code == 403
    assert admin.put(url, json={"days": 7, "reason": "Spam"}).status_code == 204
    assert _audited("community.suspend") == set_before + 1

    me = member.get("/community/me").json()
    assert me["suspended"] is True and me["suspended_until"]
    assert _read(member, theirs)["id"] == theirs
    new = {"space_id": space, "kind": "question", "title": "Hello there", "body": "x"}
    upload = {"content_type": "image/png", "size": 10}
    for method, path, body in (
        ("POST", "/community/posts", new),
        ("PUT", f"/community/posts/{own}", {"title": "Changed it", "body": "x"}),
        ("POST", f"/community/posts/{theirs}/comments", {"body": "x"}),
        ("PUT", f"/community/comments/{comment}", {"body": "x"}),
        ("PUT", f"/community/posts/{own}/answer", {"comment_id": None}),
        ("PUT", f"/community/posts/{own}/like", None),
        ("PUT", f"/community/comments/{comment}/like", None),
        ("POST", "/community/images", upload),
        ("POST", "/community/reports", {"post_id": theirs, "reason": "spam"}),
    ):
        r = member.request(method, path, json=body)
        assert (r.status_code, r.json()["code"]) == (403, "community_suspended"), path
        assert "Spam" not in r.text  # the note is for admins
    # Taking things back is fine.
    assert member.delete(f"/community/posts/{theirs}/like").status_code == 200
    assert member.delete(f"/community/comments/{comment}").status_code == 204

    listed = admin.get("/admin/community/suspensions").json()
    assert [(row["name"], row["reason"]) for row in listed] == [("Mona Adel", "Spam")]
    assert admin.delete(url).status_code == 204
    assert member.post("/community/posts", json=new).status_code == 201


def test_a_suspension_ends_by_itself(make: Make) -> None:  # noqa: F811
    admin, member = make("Admin", "admin"), make()
    url = f"/admin/community/members/{_id(member)}/suspension"
    admin.put(url, json={"days": None})
    me = member.get("/community/me").json()
    assert (me["suspended"], me["suspended_until"]) == (True, None)
    admin.put(url, json={"days": 1})  # replaces the first one
    past = datetime.now(UTC) - timedelta(minutes=1)
    _db(lambda s: s.execute(update(CommunitySuspension).values(until=past)))
    assert member.get("/community/me").json()["suspended"] is False
    assert admin.get("/admin/community/suspensions").json() == []
    # Admins can't lock each other out, and the account must exist.
    for user_id, status in ((_id(admin), 400), (uuid4(), 404)):
        r = admin.put(f"/admin/community/members/{user_id}/suspension", json={"days": 1})
        assert r.status_code == status


def test_reports_and_suspension_are_exported_and_erased(make: Make) -> None:  # noqa: F811
    admin, member = make("Admin", "admin"), make()
    _report(member, post_id=_post(admin, _space(admin)))
    admin.put(f"/admin/community/members/{_id(member)}/suspension", json={"days": 3})
    data = _db(lambda s: export_user_data(s, _id(member)))
    assert data["community_reports"][0]["note"] == "Look"
    assert len(data["community_suspension"]) == 1
    _db(lambda s: erase_user_data(s, _id(member)))
    for table in (CommunityReport, CommunitySuspension):
        assert _db(lambda s, t=table: s.scalar(select(func.count()).select_from(t))) == 0
