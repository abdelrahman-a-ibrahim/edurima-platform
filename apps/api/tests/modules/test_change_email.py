"""Changing the email of an account (#435)."""

from typing import Any
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import update

from edurima.modules.auth.models import User
from edurima.modules.auth.service import mask_email
from tests.conftest import requires_db
from tests.modules.test_auth import (  # noqa: F401
    PASSWORD,
    _change,
    _cookie_from,
    _email,
    _event_count,
    _latest_token,
    _login,
    _refresh,
    _run,
    _signup_and_verify,
    auth_settings,
    client,
)
from tests.modules.test_billing import _db
from tests.modules.test_family import CHILD_PASSWORD, _add
from tests.modules.test_family import _login as _login_child
from tests.modules.test_waitlist import make_student

pytestmark = requires_db

__all__ = ["make_student"]

ASKED = "auth.new_email_requested"
TOLD = "auth.email_change_announced"


def _ask(client: Any, email: str, password: str = PASSWORD) -> Any:  # noqa: F811
    """Ask for another email, as the settings page does."""
    return client.post(
        "/auth/email/change",
        json={"email": email, "password": password},
        headers={"X-CSRF-Token": client.cookies.get("edurima_csrf") or ""},
    )


def _confirm(client: Any, token: str | None) -> Any:  # noqa: F811
    return client.post("/auth/email/confirm", json={"token": token})


def _token(email: str) -> str | None:
    """The newest link that went to this address."""
    return _run(_latest_token(ASKED, email))


def _account(client: TestClient) -> str:  # noqa: F811
    """A signed-in account; its email."""
    email = _email()
    _signup_and_verify(client, email)
    assert _login(client, email).status_code == 200
    return email


def test_the_link_changes_the_email_and_ends_other_sessions(client: TestClient) -> None:  # noqa: F811
    old, new = _account(client), _email()
    other_device = _cookie_from(_login(client, old), "edurima_refresh")
    here = _cookie_from(_login(client, old), "edurima_refresh")
    client.post("/auth/password-reset", json={"email": old})
    reset = _run(_latest_token("auth.password_reset_requested", old))

    assert _ask(client, new.upper()).status_code == 202
    # Nothing changes before the link is opened, and the old address heard about it.
    assert client.get("/me").json()["email"] == old
    assert _run(_event_count(TOLD, old)) == 1
    # The person can see in their export which address they asked for.
    assert [x["email"] for x in client.get("/me/export").json()["new_emails"]] == [new]

    token = _token(new)
    client.cookies.set("edurima_refresh", here, path="/auth")
    assert _confirm(client, token).status_code == 204
    assert _confirm(client, token).json()["code"] == "invalid_token"  # once only
    me = client.get("/me").json()
    assert (me["email"], me["email_verified"]) == (new, True)
    assert _run(_event_count(TOLD, old)) == 2

    # This browser stays, the other one is out, and only the new email logs in.
    assert _refresh(client, other_device).status_code == 401
    assert _refresh(client, here).status_code == 200
    assert _login(client, old).status_code == 401
    assert _login(client, new).status_code == 200
    # A reset link that waits in the old mailbox is dead.
    body = {"token": reset, "new_password": "Another-Strong-Pass-2028!"}
    assert client.post("/auth/password-reset/confirm", json=body).status_code == 400


def test_a_browser_that_is_not_signed_in_ends_every_session(client: TestClient) -> None:  # noqa: F811
    old, new = _account(client), _email()
    device = _cookie_from(_login(client, old), "edurima_refresh")
    assert _ask(client, new).status_code == 202
    # The link is opened on a phone where somebody else is signed in.
    client.cookies.clear()
    stranger = _account(client)
    theirs = client.cookies.get("edurima_refresh")
    assert _confirm(client, _token(new)).status_code == 204
    assert client.get("/me").json()["email"] == stranger
    assert _refresh(client, str(theirs)).status_code == 200
    assert _refresh(client, device).status_code == 401


def test_a_taken_address_gets_nothing_and_the_answer_is_the_same(client: TestClient) -> None:  # noqa: F811
    taken = _account(client)
    client.cookies.clear()
    mine, free = _account(client), _email()
    answers = [_ask(client, x) for x in (free, taken)]
    assert answers[0].status_code == answers[1].status_code == 202
    assert answers[0].json() == answers[1].json()
    assert _token(taken) is None
    # The old address hears the same in both cases, and only the newest request counts.
    assert _run(_event_count(TOLD, mine)) == 2
    assert _confirm(client, _token(free)).status_code == 400


def test_somebody_signs_up_with_the_address_first(client: TestClient) -> None:  # noqa: F811
    mine, new = _account(client), _email()
    assert _ask(client, new).status_code == 202
    token = _token(new)
    _signup_and_verify(client, new)
    assert _confirm(client, token).json()["code"] == "invalid_token"
    assert _login(client, mine).status_code == 200


def test_a_new_password_cancels_the_change(client: TestClient) -> None:  # noqa: F811
    """Whoever knew the old password can't use the link they asked for."""
    old = _account(client)
    first, second = _email(), _email()
    fresh = "Fresh-Kettle-Orbit-2029"
    assert _ask(client, first).status_code == 202
    assert _change(client, PASSWORD, fresh).status_code == 204
    assert _confirm(client, _token(first)).status_code == 400

    assert _ask(client, second, fresh).status_code == 202
    client.post("/auth/password-reset", json={"email": old})
    body = {
        "token": _run(_latest_token("auth.password_reset_requested", old)),
        "new_password": "Another-Strong-Pass-2028!",
    }
    assert client.post("/auth/password-reset/confirm", json=body).status_code == 204
    assert _confirm(client, _token(second)).status_code == 400


def test_what_is_refused(client: TestClient, make_student: Any) -> None:  # noqa: F811
    mine = _account(client)
    assert _ask(client, mine.upper()).json()["reason"] == "same_email"
    assert _ask(client, "not an address").status_code == 422
    # Without the header a foreign site could send it.
    body = {"email": _email(), "password": PASSWORD}
    assert client.post("/auth/email/change", json=body).status_code == 403
    # An account of Google without a password proves nothing: it sets one first.
    query = update(User).where(User.email == mine).values(password_hash=None, google_sub=mine)
    _db(lambda s: s.execute(query))
    assert _ask(client, _email()).json()["code"] == "wrong_password"
    # A child's account belongs to the guardian.
    child, device = _add(make_student()), make_student().client
    assert _login_child(device, child["username"]).status_code == 200
    assert _ask(device, _email(), CHILD_PASSWORD).status_code in (403, 409)
    client.cookies.clear()
    assert _ask(client, _email()).status_code in (401, 403)


def test_google_keeps_working(client: TestClient) -> None:  # noqa: F811
    old, new, sub = _account(client), _email(), uuid4().hex
    _db(lambda s: s.execute(update(User).where(User.email == old).values(google_sub=sub)))
    assert _ask(client, new).status_code == 202
    assert _confirm(client, _token(new)).status_code == 204
    assert client.get("/me/export").json()["account"]["google_sub"] == sub


def test_password_guesses_are_limited(client: TestClient) -> None:  # noqa: F811
    _account(client)
    codes = [_ask(client, _email(), "Not-The-Password-1").status_code for _ in range(6)]
    assert codes == [400] * 5 + [429]


def test_mask() -> None:
    assert mask_email("nour@gmail.com") == "n•••@gmail.com"
