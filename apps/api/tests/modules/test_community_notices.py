"""Notices about comments, replies and accepted answers (#359)."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text, update

from edurima.core.config import Settings
from edurima.core.privacy import erase_user_data, export_user_data
from edurima.core.queue.models import Job
from edurima.modules.community import notices
from edurima.modules.community.models import CommunityComment, CommunityNotice, CommunityPost
from edurima.modules.learning.service import grant_cohort_access
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from tests.conftest import requires_db
from tests.modules.test_billing import _db, app_settings  # noqa: F401
from tests.modules.test_community import (  # noqa: F401
    Make,
    _clean,
    _cohort,
    _comment,
    _id,
    _post,
    _space,
    make,
)

pytestmark = requires_db
SEND = "notifications.send_community_activity"


def _seen(client: TestClient) -> list[tuple[str, str, str]]:
    """The member's notices: kind, who, about which post."""
    rows = client.get("/community/notices").json()
    return [(row["kind"], row["actor"]["name"], row["post_title"]) for row in rows]


def _unread(client: TestClient) -> int:
    """The number on the bell."""
    return int(client.get("/community/me").json()["unread"])


def _run_email_checks(client: TestClient, settings: Settings) -> list[bool]:
    """What the worker does five minutes later, for all notices of a member, oldest first."""
    ids = _db(
        lambda s: s.scalars(
            select(CommunityNotice.id)
            .where(CommunityNotice.user_id == _id(client))
            .order_by(CommunityNotice.id)
        )
    )
    return [_db(lambda s, i=i: notices.email_notice(s, settings, i)) for i in ids]


def _emails(client: TestClient) -> list[dict[str, Any]]:
    """Emails queued for this member."""
    jobs = _db(lambda s: s.scalars(select(Job).where(Job.kind == SEND).order_by(Job.created_at)))
    return [j.payload for j in jobs if j.payload.get("email", "").startswith(_id(client).hex)]


def test_who_is_told(make: Make) -> None:  # noqa: F811
    admin, asker, helper, third = (
        make("Edurima Team", "admin"), make(), make("Omar Ali"), make("Ziad Nour"),
    )  # fmt: skip
    post = _post(asker, _space(admin), title="Why does it fail?")
    comment = _comment(helper, post)
    assert _seen(asker) == [("comment", "Omar A.", "Why does it fail?")]
    # A reply tells the person replied to, and the asker once.
    reply = _comment(third, post, "And this", parent_id=comment)
    assert _seen(helper) == [("reply", "Ziad N.", "Why does it fail?")]
    assert _seen(asker)[0][:2] == ("comment", "Ziad N.")
    # A reply to a reply tells the person who wrote that reply.
    _comment(asker, post, "Thanks", parent_id=reply)
    assert _seen(third) == [("reply", "Mona A.", "Why does it fail?")]
    assert len(_seen(helper)) == 1
    # Own actions tell nobody.
    assert len(_seen(asker)) == 2
    _comment(asker, post, "More details")
    assert len(_seen(asker)) == 2

    # Accepting, taking back and accepting again tells once.
    for chosen in (comment, None, comment):
        asker.put(f"/community/posts/{post}/answer", json={"comment_id": chosen})
    assert [kind for kind, _, _ in _seen(helper)] == ["answer", "reply"]


def test_reading(make: Make) -> None:  # noqa: F811
    admin, asker, helper = make("Admin", "admin"), make(), make("Omar Ali")
    space = _space(admin)
    first, second = _post(asker, space), _post(asker, space)
    for post in (first, second, second):
        _comment(helper, post)
    assert _unread(asker) == 3
    assert helper.post("/community/notices/read", json={}).status_code == 204  # only their own
    assert _unread(asker) == 3
    asker.post("/community/notices/read", json={"post_id": second})
    assert _unread(asker) == 1
    asker.post("/community/notices/read", json={})
    assert _unread(asker) == 0 and len(_seen(asker)) == 3


def test_nothing_about_what_they_cannot_open(
    make: Make,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    admin, member, helper = make("Admin", "admin"), make(), make("Omar Ali")
    cohort_id, course_id = _cohort()
    space = _space(admin, course_id=str(course_id))
    for person in (member, helper):
        _db(
            lambda s, p=person: grant_cohort_access(
                s, user_id=_id(p), cohort_id=cohort_id, source="manual", order_id=None
            )
        )
    post = _post(member, space)
    _comment(helper, post)
    assert _unread(member) == 1
    # Refunded: the earlier notice disappears, its email is not sent, and no new one is stored.
    _db(
        lambda s: s.execute(
            text("UPDATE enrollments SET status = 'cancelled' WHERE user_id = :u"),
            {"u": _id(member)},
        )
    )
    assert _seen(member) == [] and _unread(member) == 0
    assert _run_email_checks(member, app_settings) == [False]
    _comment(helper, post)
    stored = _db(lambda s: s.scalar(select(func.count()).select_from(CommunityNotice)))
    assert stored == 1


def test_one_email_per_post_until_they_come_back(
    make: Make,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    admin, asker, helper = make("Admin", "admin"), make("Mona Adel"), make("Omar Ali")
    post = _post(asker, _space(admin), title="Why does it fail?")
    comment = _comment(helper, post, "a secret text")
    _comment(helper, post)
    assert _run_email_checks(asker, app_settings) == [True, False]
    [email] = _emails(asker)
    assert (email["kind"], email["actor"], email["name"]) == ("comment", "Omar A.", "Mona Adel")
    assert email["link"].endswith(f"/en/community/{post}#comment-{comment}")
    assert "secret" not in str(email)
    # Back in the platform; the next comment is worth an email again.
    asker.post("/community/notices/read", json={"post_id": post})
    _comment(helper, post)
    assert _run_email_checks(asker, app_settings) == [False, False, True]


def test_no_email_when_read_switched_off_or_gone(
    make: Make,  # noqa: F811
    app_settings: Settings,  # noqa: F811
) -> None:
    admin, asker, helper = make("Admin", "admin"), make(), make("Omar Ali")
    space = _space(admin)

    def check(prepare: Any) -> list[bool]:
        """One new comment, then ``prepare``, then the worker."""
        _db(lambda s: s.execute(delete(CommunityNotice)))
        prepare(_comment(helper, _post(asker, space)))
        return _run_email_checks(asker, app_settings)

    assert check(lambda _: asker.post("/community/notices/read", json={})) == [False]
    assert check(lambda c: helper.delete(f"/community/comments/{c}")) == [False]
    for table in (CommunityComment, CommunityPost):
        hide = update(table).values(hidden_at=func.now())
        # The author still sees their own hidden post, but not the hidden comment.
        expected = [table is CommunityPost]
        assert check(lambda _, h=hide: _db(lambda s: s.execute(h))) == expected
    assert asker.put("/community/me", json={"email_notices": False}).status_code == 204
    assert asker.get("/community/me").json()["email_notices"] is False
    assert check(lambda _: None) == [False]
    asker.put("/community/me", json={"email_notices": True})
    assert check(lambda _: None) == [True]


def test_the_email_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    mail = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mail)
    payload = {
        "email": "a@example.com",
        "name": "Mona",
        "kind": "reply",
        "actor": "Omar A.",
        "post_title": "<b>Title</b> {name}",
        "link": "https://x/y",
        "settings_link": "https://x/off",
    }
    for locale, words in (("en", "New reply from Omar A."), ("ar", "رد جديد من Omar A.")):
        asyncio.run(handlers.send_community_activity(None, {**payload, "locale": locale}))  # type: ignore[arg-type]
        sent = mail.sent[-1]
        assert words in sent.subject
        assert "<b>Title</b>" not in sent.html and "https://x/off" in sent.html
        assert "https://x/off" in sent.text


def test_titles_are_one_line(make: Make) -> None:  # noqa: F811
    admin, member = make("Admin", "admin"), make()
    post = _post(member, _space(admin), title="  Two\r\nlines\t here ")
    assert member.get(f"/community/posts/{post}").json()["title"] == "Two lines here"


def test_old_notices_export_and_erasure(make: Make) -> None:  # noqa: F811
    admin, asker, helper = make("Admin", "admin"), make(), make("Omar Ali")
    post = _post(asker, _space(admin))
    _comment(helper, post)
    asker.put("/community/me", json={"email_notices": False})
    assert _db(notices.purge_old) == 0
    data = _db(lambda s: export_user_data(s, _id(asker)))
    assert UUID(data["community_notices"][0]["post_id"]) == UUID(post)
    # The one who commented leaves: the notice about them goes too.
    _db(lambda s: erase_user_data(s, _id(helper)))
    assert _seen(asker) == []
    _comment(admin, post)
    old = datetime.now(UTC) - timedelta(days=91)
    _db(lambda s: s.execute(update(CommunityNotice).values(created_at=old)))
    assert _db(notices.purge_old) == 1
