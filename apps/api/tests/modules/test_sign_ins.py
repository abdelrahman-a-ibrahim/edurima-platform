"""Where an account is signed in, and the email about a new browser (#468)."""

from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from edurima.core.queue.models import OutboxEvent
from edurima.core.queue.registry import JobContext
from edurima.modules.auth import sign_ins
from edurima.modules.auth.models import RefreshToken, User
from edurima.modules.auth.sign_ins import Browser, describe
from edurima.modules.notifications import handlers
from edurima.modules.notifications.mailer import MemoryMailer
from tests.conftest import requires_db
from tests.modules.test_auth import (
    PASSWORD,
    _email,
    _login,
    _signup_and_verify,
    auth_settings,
    client,
)
from tests.modules.test_billing import _db
from tests.modules.test_family import CHILD_PASSWORD, _add
from tests.modules.test_waitlist import make_student

__all__ = ["auth_settings", "client", "make_student"]
pytestmark = requires_db

WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
CHROME = WINDOWS + "Chrome/143.0.0.0 Safari/537.36"
EDGE = CHROME + " Edg/143.0.0.0"
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 26_1 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/26.1 Mobile/15E148 Safari/604.1"
)


def _as_browser(client: TestClient, email: str, agent: str = CHROME, **extra: Any) -> Any:
    """Sign in from a browser that was never here: no cookies at all."""
    client.cookies.clear()
    return client.post(
        "/auth/login",
        json={"email": email, "password": PASSWORD, **extra},
        headers={"User-Agent": agent},
    )


def _again(client: TestClient, email: str) -> Any:
    """Log out and sign in again in the same browser."""
    assert client.post("/auth/logout").status_code == 204
    return _login(client, email)


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies.get("edurima_csrf") or ""}


def _notices(email: str) -> list[dict[str, Any]]:
    """What the emails to ``email`` about a new browser say, oldest first."""
    query = (
        select(OutboxEvent.payload)
        .where(
            OutboxEvent.topic == "auth.new_browser", OutboxEvent.payload["email"].astext == email
        )
        .order_by(OutboxEvent.id)
    )

    async def read(session: Any) -> list[dict[str, Any]]:
        return list(await session.scalars(query))

    return _db(read)  # type: ignore[no-any-return]


# --- Names ------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("agent", "browser", "system"),
    [
        (CHROME, "Chrome", "Windows"),
        (EDGE, "Edge", "Windows"),
        (IPHONE, "Safari", "iPhone"),
        ("Mozilla/5.0 (iPad; CPU OS 18_0 like Mac OS X) CriOS/143 Safari/604.1", "Chrome", "iPad"),
        ("Mozilla/5.0 (Linux; Android 16) SamsungBrowser/29.0 Chrome/136 Mobile Safari/537.36",
         "Samsung Internet", "Android"),
        ("Mozilla/5.0 (X11; Linux x86_64) Gecko/20100101 Firefox/146.0", "Firefox", "Linux"),
        ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/143 Safari/537.36 OPR/125",
         "Opera", "macOS"),
        ("curl/8.7.1", None, None),
        (None, None, None),
    ],
)  # fmt: skip
def test_user_agents_become_names_people_know(
    agent: str | None, browser: str | None, system: str | None
) -> None:
    assert describe(agent) == Browser(browser, system)


# --- The list ---------------------------------------------------------------------------
def test_the_list_shows_each_session_and_marks_this_one(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    _as_browser(client, email, CHROME)
    _as_browser(client, email, IPHONE)
    # A refresh is a use of the same session, not another one.
    assert client.post("/auth/refresh", headers={"User-Agent": IPHONE}).status_code == 200

    here, other = client.get("/me/sign-ins").json()
    assert (here["browser"], here["system"], here["current"]) == ("Safari", "iPhone", True)
    assert (other["browser"], other["system"], other["current"]) == ("Chrome", "Windows", False)
    assert here["first_used_at"] < here["last_used_at"]
    assert other["first_used_at"] == other["last_used_at"]
    # Nothing that opens the session or tells the address.
    assert set(here) == {
        "id", "browser", "system", "country", "first_used_at", "last_used_at", "current",
    }  # fmt: skip


def test_ending_one_session_leaves_the_others(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    _as_browser(client, email, CHROME)
    first = dict(client.cookies)
    _as_browser(client, email, IPHONE)
    other = next(s for s in client.get("/me/sign-ins").json() if not s["current"])
    url = f"/me/sign-ins/{other['id']}"
    assert client.delete(url).status_code == 403
    assert client.delete(url, headers=_csrf(client)).status_code == 204

    assert [s["current"] for s in client.get("/me/sign-ins").json()] == [True]
    # It ended already.
    assert client.delete(url, headers=_csrf(client)).status_code == 404
    assert client.post("/auth/refresh").status_code == 200
    # The ended one gets no new access token.
    client.cookies.clear()
    ended = client.post("/auth/refresh", cookies={"edurima_refresh": first["edurima_refresh"]})
    assert ended.status_code == 401


def test_nobody_ends_the_session_of_another_person(client: TestClient) -> None:
    victim, stranger = _email(), _email()
    _signup_and_verify(client, victim)
    _signup_and_verify(client, stranger)
    _as_browser(client, victim)
    [target] = client.get("/me/sign-ins").json()
    refresh = client.cookies["edurima_refresh"]

    _as_browser(client, stranger)
    assert target["id"] not in {s["id"] for s in client.get("/me/sign-ins").json()}
    for sign_in in (target["id"], str(uuid4())):
        answer = client.delete(f"/me/sign-ins/{sign_in}", headers=_csrf(client))
        assert answer.status_code == 404
    # "All the others" means the stranger's own others.
    assert client.delete("/me/sign-ins", headers=_csrf(client)).status_code == 204
    client.cookies.clear()
    still = client.post("/auth/refresh", cookies={"edurima_refresh": refresh})
    assert still.status_code == 200


def test_ending_all_the_others_keeps_this_one(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    _as_browser(client, email, CHROME)
    _as_browser(client, email, IPHONE)
    assert client.delete("/me/sign-ins", headers=_csrf(client)).status_code == 204
    [left] = client.get("/me/sign-ins").json()
    assert left["current"] and client.post("/auth/refresh").status_code == 200


def test_visitors_have_no_list(client: TestClient) -> None:
    assert client.get("/me/sign-ins").status_code == 401


# --- The email --------------------------------------------------------------------------
def test_only_a_new_browser_is_announced(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    # The first sign-in ever is silent, and so is the same browser later.
    _as_browser(client, email)
    assert _again(client, email).status_code == 200
    # A refresh in between doesn't make the browser a stranger.
    assert client.post("/auth/refresh").status_code == 200
    assert _again(client, email).status_code == 200
    assert _notices(email) == []

    # The same kind of browser on another computer is new all the same.
    _as_browser(client, email, CHROME)
    [notice] = _notices(email)
    assert (notice["browser"], notice["system"], notice["student"]) == ("Chrome", "Windows", "")
    assert _again(client, email).status_code == 200
    assert len(_notices(email)) == 1


def test_a_wrong_password_is_not_a_sign_in(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    _as_browser(client, email)
    client.cookies.clear()
    assert _login(client, email, "Wrong-Password-123").status_code == 401
    assert _notices(email) == []


def test_many_new_browsers_do_not_flood_the_inbox(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sign_ins, "NOTICES_PER_DAY", 3)
    email = _email()
    _signup_and_verify(client, email)
    # The first one is silent and counts as a new browser of today.
    for _ in range(5):
        assert _as_browser(client, email, sign_out_oldest=True).status_code == 200
    assert len(_notices(email)) == 2


def test_the_cookie_is_closed_to_scripts_and_never_stored(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    response = _as_browser(client, email)
    [header] = [
        h for h in response.headers.get_list("set-cookie") if h.startswith("edurima_browser=")
    ]
    assert "HttpOnly" in header and "Path=/auth" in header and "SameSite=lax" in header
    token = client.cookies["edurima_browser"]

    async def stored(session: Any) -> list[str | None]:
        return list(
            await session.scalars(
                select(RefreshToken.browser_hash).join(User).where(User.email == email)
            )
        )

    [hashed] = _db(stored)
    assert hashed and token not in hashed
    # Another account in the same browser gets another value.
    second = _email()
    _signup_and_verify(client, second)
    assert _login(client, second).status_code == 200
    assert client.cookies["edurima_browser"] == token
    email = second
    assert _db(stored) != [hashed]
    # It stays after a logout, otherwise the browser would be new every time.
    client.post("/auth/logout")
    assert client.cookies["edurima_browser"] == token


def test_a_value_we_did_not_make_is_replaced(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    client.cookies.set("edurima_browser", "x" * 500, domain="testserver.local", path="/auth")
    response = _login(client, email)
    assert response.status_code == 200
    assert "edurima_browser=" + "x" * 500 not in str(response.headers)


def test_the_guardian_hears_about_a_childs_account(make_student: Any) -> None:
    guardian, device = make_student(), make_student()
    child = _add(guardian)
    _db(lambda s: s.execute(update(User).where(User.email == guardian.email).values(locale="en")))
    for _ in range(2):
        device.client.cookies.clear()
        body = {"email": child["username"], "password": CHILD_PASSWORD}
        assert device.client.post("/auth/login", json=body).status_code == 200
    # The guardian's own sign-in was their first; the child's second browser is news.
    [notice] = _notices(guardian.email)
    assert (notice["student"], notice["locale"]) == ("Omar", "en")


@pytest.mark.parametrize(
    ("student", "path", "subject"),
    [
        ("", "/en/settings#sign-ins", "New sign-in to your Edurima account"),
        ("Omar", "/en/family", "New sign-in to Omar's Edurima account"),
    ],
)
async def test_the_email_leads_to_the_place_that_helps(
    monkeypatch: pytest.MonkeyPatch, student: str, path: str, subject: str
) -> None:
    mailer = MemoryMailer()
    monkeypatch.setattr(handlers, "get_mailer", lambda: mailer)
    payload = {
        "email": "a@example.com", "name": "Mona", "locale": "en", "student": student,
        "browser": None, "system": "Windows", "at": "2026-12-26T12:00:00+00:00",
    }  # fmt: skip
    ctx = JobContext(job_id=uuid4(), tenant_id=None, attempt=1, session=None)  # type: ignore[arg-type]
    await handlers.send_new_browser_email(ctx, payload)
    [message] = mailer.sent
    assert message.subject == subject and path in message.html and path in message.text
    # What we don't know is left out, and the time names its offset.
    assert "None" not in message.html + message.text and "Browser" not in message.text
    assert "14:00 Cairo time (GMT+2)" in message.text
