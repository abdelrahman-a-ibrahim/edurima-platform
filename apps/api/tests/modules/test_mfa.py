"""Two-step sign-in for admins and instructors (#149): TOTP, recovery codes, sessions."""

import time
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import create_async_engine

from edurima.core.config import Settings
from edurima.core.observability import LOGIN_FAILURES, STAFF_NEW_LOCATIONS
from edurima.main import create_app
from edurima.modules.auth import mfa, service
from edurima.modules.auth.models import User
from tests.conftest import AS_EDURIMA, TEST_DATABASE_URL, requires_db
from tests.modules.test_auth import (  # noqa: F401
    PASSWORD,
    _email,
    _event_count,
    _login,
    _refresh,
    _run,
    _signup_and_verify,
    auth_settings,
    client,
)

# RFC 6238 appendix B test secret ("12345678901234567890"), base32.
RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


# --- Primitives (no database) ---------------------------------------------------------
def test_codes_match_the_rfc_test_vectors() -> None:
    # The RFC lists 8-digit codes; authenticator apps show the last 6.
    assert mfa.code_for(RFC_SECRET, 59) == "287082"
    assert mfa.code_for(RFC_SECRET, 1111111109) == "081804"
    assert mfa.code_for(RFC_SECRET, 1234567890) == "005924"


def test_a_code_works_once_and_tolerates_small_clock_drift() -> None:
    now = 1_800_000_000.0
    step = mfa.current_step(now)
    code = mfa.code_for(RFC_SECRET, now)
    assert mfa.match_step(RFC_SECRET, code, after_step=None, now=now) == step
    # The same code again, after it was used: refused.
    assert mfa.match_step(RFC_SECRET, code, after_step=step, now=now) is None
    # A phone 30 seconds behind still works; two minutes behind doesn't.
    late = mfa.code_for(RFC_SECRET, now - 30)
    assert mfa.match_step(RFC_SECRET, late, after_step=None, now=now) == step - 1
    stale = mfa.code_for(RFC_SECRET, now - 120)
    assert mfa.match_step(RFC_SECRET, stale, after_step=None, now=now) is None
    # Not six digits: refused without trying.
    assert mfa.match_step(RFC_SECRET, "12ab56", after_step=None, now=now) is None


def test_secret_encryption_is_bound_to_the_user() -> None:
    key = "a" * 43
    owner, other = uuid4(), uuid4()
    stored = mfa.encrypt_secret(RFC_SECRET, user_id=owner, encryption_key=key)
    assert RFC_SECRET not in stored
    assert mfa.decrypt_secret(stored, user_id=owner, encryption_key=key) == RFC_SECRET
    # Copied onto another account, or read with another key: unusable.
    assert mfa.decrypt_secret(stored, user_id=other, encryption_key=key) is None
    assert mfa.decrypt_secret(stored, user_id=owner, encryption_key="b" * 43) is None


def test_recovery_codes_ignore_typing_style() -> None:
    codes = mfa.new_recovery_codes()
    assert len(set(codes)) == 10
    code = codes[0]
    assert mfa.looks_like_recovery_code(code)
    assert not mfa.looks_like_recovery_code("123456")
    sloppy = code.lower().replace("-", " ")
    assert mfa.hash_recovery_code(sloppy) == mfa.hash_recovery_code(code)


# --- Over HTTP ---------------------------------------------------------------------
async def _set_role(email: str, role: str) -> None:
    engine = create_async_engine(TEST_DATABASE_URL, connect_args=AS_EDURIMA)
    async with engine.begin() as conn:
        await conn.execute(update(User).where(User.email == email).values(role=role))
    await engine.dispose()


async def _stored_secret(email: str) -> str | None:
    engine = create_async_engine(TEST_DATABASE_URL, connect_args=AS_EDURIMA)
    async with engine.connect() as conn:
        value = await conn.scalar(select(User.mfa_secret_encrypted).where(User.email == email))
    await engine.dispose()
    return value


def _new_admin(http: TestClient) -> str:
    email = _email()
    _signup_and_verify(http, email)
    _run(_set_role(email, "admin"))
    return email


def _enrol(http: TestClient, email: str, at: float | None = None) -> tuple[str, list[str]]:
    """Log in as a new admin and set up the authenticator; returns secret and codes.

    ``at`` fixes the moment the enable code is made for, so a test can replay
    exactly that code even if a 30-second step ends in between.
    """
    challenge = _login(http, email).json()
    assert challenge["mfa"] == "setup"
    setup = http.post("/auth/mfa/setup", json={"mfa_token": challenge["mfa_token"]}).json()
    enabled = http.post(
        "/auth/mfa/enable",
        json={"mfa_token": challenge["mfa_token"], "code": mfa.code_for(setup["secret"], at)},
    )
    assert enabled.status_code == 200
    return setup["secret"], enabled.json()["recovery_codes"]


@requires_db
def test_admin_must_set_up_mfa_before_any_session(client: TestClient) -> None:  # noqa: F811
    email = _new_admin(client)
    response = _login(client, email)
    body: dict[str, Any] = response.json()

    # The password alone gives no session: no cookies, and /me is refused.
    assert body["mfa"] == "setup"
    assert "edurima_access" not in response.cookies
    assert client.get("/me").status_code == 401
    # The step token is not an access token.
    bearer = {"Authorization": f"Bearer {body['mfa_token']}"}
    assert client.get("/me", headers=bearer).status_code == 401

    setup = client.post("/auth/mfa/setup", json={"mfa_token": body["mfa_token"]}).json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/Edurima%3A")
    assert setup["qr_svg"].startswith("data:image/svg+xml")
    # Stored encrypted, never as the plain secret.
    stored = _run(_stored_secret(email))
    assert stored and setup["secret"] not in stored

    # A wrong first code doesn't turn MFA on.
    wrong = client.post("/auth/mfa/enable", json={"mfa_token": body["mfa_token"], "code": "000000"})
    assert wrong.status_code == 401
    assert wrong.json()["code"] == "invalid_mfa_code"

    enabled = client.post(
        "/auth/mfa/enable",
        json={"mfa_token": body["mfa_token"], "code": mfa.code_for(setup["secret"])},
    )
    assert enabled.status_code == 200
    assert len(enabled.json()["recovery_codes"]) == 10
    # Logged in, with an MFA session that reaches admin routes.
    assert client.get("/me").json()["mfa_enabled"] is True
    assert client.get("/test/admin-only").status_code == 200


@requires_db
def test_login_with_a_code_and_codes_never_work_twice(client: TestClient) -> None:  # noqa: F811
    email = _new_admin(client)
    at = time.time()
    secret, _ = _enrol(client, email, at)
    client.cookies.clear()

    token = _login(client, email).json()
    assert token["mfa"] == "verify"
    # The code used to turn MFA on was just used: replaying it fails.
    replay = client.post(
        "/auth/mfa/verify", json={"mfa_token": token["mfa_token"], "code": mfa.code_for(secret, at)}
    )
    assert replay.status_code == 401
    # The next code (as if 30 seconds later) works.
    fresh = mfa.code_for(secret, at + 30)
    ok = client.post("/auth/mfa/verify", json={"mfa_token": token["mfa_token"], "code": fresh})
    assert ok.status_code == 200
    assert client.get("/test/admin-only").status_code == 200
    # Turning it on again is refused.
    setup_again = client.post("/auth/mfa/setup", json={"mfa_token": token["mfa_token"]})
    assert setup_again.status_code == 409


@requires_db
def test_recovery_codes_work_once(client: TestClient) -> None:  # noqa: F811
    email = _new_admin(client)
    _, codes = _enrol(client, email)
    client.cookies.clear()

    def verify(code: str) -> int:
        token = _login(client, email).json()["mfa_token"]
        response = client.post("/auth/mfa/verify", json={"mfa_token": token, "code": code})
        return response.status_code

    # Lower case and spaces are fine; the same code a second time isn't.
    assert verify(codes[0].lower().replace("-", " ")) == 200
    client.cookies.clear()
    assert verify(codes[0]) == 401


@requires_db
def test_sessions_without_mfa_end_when_the_account_becomes_admin(client: TestClient) -> None:  # noqa: F811
    email = _email()
    _signup_and_verify(client, email)
    # Students log in with a password only.
    assert _login(client, email).json()["role"] == "student"
    assert client.get("/me").status_code == 200

    _run(_set_role(email, "admin"))
    # The old session can't be refreshed into an admin session without MFA.
    assert client.post("/auth/refresh").status_code == 401


# --- Session length (#252) -------------------------------------------------------------
def _travel(monkeypatch: pytest.MonkeyPatch, hours: float) -> None:
    """Make the auth service believe ``hours`` have passed since now."""
    later = datetime.now(UTC) + timedelta(hours=hours)
    monkeypatch.setattr(service, "_now", lambda: later)


@requires_db
def test_staff_sessions_end_12_hours_after_login_even_when_active(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = _new_admin(client)
    enrolled = _enrol(client, email)
    assert enrolled
    token = client.cookies.get("edurima_refresh") or ""

    # Active at hour 11: the refresh works, but the new token keeps the login-time expiry...
    _travel(monkeypatch, 11)
    rotated = _refresh(client, token)
    assert rotated.status_code == 200
    # ...and the refresh cookie lives only until then (about 1 hour left, not 30 days).
    cookie = next(
        c for c in rotated.headers.get_list("set-cookie") if c.startswith("edurima_refresh=")
    )
    max_age = int(cookie.split("Max-Age=", 1)[1].split(";", 1)[0])
    assert max_age <= 3600
    newest = cookie.split(";", 1)[0].split("=", 1)[1]

    # Past 12 hours from login: refused, so the admin logs in again (with MFA).
    _travel(monkeypatch, 12.5)
    assert _refresh(client, newest).status_code == 401


@requires_db
def test_student_sessions_slide_past_12_hours(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = _email()
    _signup_and_verify(client, email)
    first = _login(client, email)
    token = first.cookies.get("edurima_refresh") or ""

    # A day later, a student's session still refreshes, for another 30 days.
    _travel(monkeypatch, 24)
    rotated = _refresh(client, token)
    assert rotated.status_code == 200
    cookie = next(
        c for c in rotated.headers.get_list("set-cookie") if c.startswith("edurima_refresh=")
    )
    assert int(cookie.split("Max-Age=", 1)[1].split(";", 1)[0]) > 29 * 24 * 3600


# --- Security signals (#154) ----------------------------------------------------------
def _value(counter: Any) -> float:
    """Current value of a Prometheus counter (or one labelled child)."""
    return float(counter._value.get())


@requires_db
def test_failed_sign_ins_are_counted_per_step(client: TestClient) -> None:  # noqa: F811
    email = _new_admin(client)
    _enrol(client, email)
    client.cookies.clear()
    password, code = LOGIN_FAILURES.labels("password"), LOGIN_FAILURES.labels("mfa")
    before = _value(password), _value(code)

    # Wrong password and unknown email both count as the password step.
    client.post("/auth/login", json={"email": email, "password": "wrong password here"})
    client.post("/auth/login", json={"email": _email(), "password": "wrong password here"})
    assert (_value(password), _value(code)) == (before[0] + 2, before[1])
    # Right password, wrong code: the second step.
    token = _login(client, email).json()["mfa_token"]
    client.post("/auth/mfa/verify", json={"mfa_token": token, "code": "000000"})
    assert (_value(password), _value(code)) == (before[0] + 2, before[1] + 1)


@requires_db
def test_staff_sign_in_from_a_new_country_is_flagged_once(auth_settings: Settings) -> None:  # noqa: F811
    settings = auth_settings.model_copy(update={"trust_proxy_headers": True})
    with TestClient(create_app(settings)) as c:
        email = _new_admin(c)
        _, codes = _enrol(c, email)

        def sign_in(code: str, country: str) -> float:
            """Sign in with a recovery code from ``country``; return the alert count."""
            c.cookies.clear()
            headers = {"cf-ipcountry": country, "cf-connecting-ip": "203.0.113.9"}
            token = _login(c, email).json()["mfa_token"]
            body = {"mfa_token": token, "code": code}
            assert c.post("/auth/mfa/verify", json=body, headers=headers).status_code == 200
            return _value(STAFF_NEW_LOCATIONS)

        before = _value(STAFF_NEW_LOCATIONS)
        # First known country: nothing to compare with. Then a new one, then known ones.
        assert sign_in(codes[0], "EG") == before
        assert sign_in(codes[1], "SA") == before + 1
        assert sign_in(codes[2], "SA") == before + 1
        assert sign_in(codes[3], "EG") == before + 1


# --- Any account can turn it on (#402) -------------------------------------------------
def _send(http: TestClient, path: str, **body: str) -> Any:
    """A request from a logged-in browser."""
    csrf = {"X-CSRF-Token": http.cookies.get("edurima_csrf") or ""}
    return http.post(path, json=body, headers=csrf)


def _turn_on(http: TestClient) -> tuple[str, list[str]]:
    """Set it up from the settings page; returns the secret and the recovery codes."""
    begun = _send(http, "/auth/mfa/start", password=PASSWORD).json()
    assert begun["mfa"] == "setup"
    token = {"mfa_token": begun["mfa_token"]}
    secret = _send(http, "/auth/mfa/setup", **token).json()["secret"]
    # The code of the step before: the current one stays unused for the test.
    code = mfa.code_for(secret, time.time() - 30)
    enabled = _send(http, "/auth/mfa/enable", **token, code=code)
    assert enabled.status_code == 200, enabled.text
    return secret, enabled.json()["recovery_codes"]


@requires_db
def test_a_student_turns_it_on_and_off(client: TestClient) -> None:  # noqa: F811
    email = _email()
    _signup_and_verify(client, email)
    # Another device, with only the password.
    _login(client, email)
    elsewhere = client.cookies.get("edurima_refresh") or ""
    client.cookies.clear()
    _login(client, email)

    # A stolen session isn't enough: the password comes first.
    wrong = _send(client, "/auth/mfa/start", password="not my password")
    assert (wrong.status_code, wrong.json()["code"]) == (400, "wrong_password")
    secret, codes = _turn_on(client)
    assert client.get("/me").json()["mfa_enabled"] is True
    assert _run(_event_count("auth.second_step_changed", email)) == 1
    kept = client.cookies.get("edurima_refresh") or ""

    # The other device has to sign in again, this one goes on.
    assert _refresh(client, elsewhere).status_code == 401
    assert _refresh(client, kept).status_code == 200
    client.cookies.clear()
    assert _login(client, email).json()["mfa"] == "verify"

    # Back in with a recovery code; turning it off needs both proofs.
    token = _login(client, email).json()["mfa_token"]
    assert _send(client, "/auth/mfa/verify", mfa_token=token, code=codes[0]).status_code == 200
    off = "/auth/mfa/disable"
    assert _send(client, off, password="not my password", code=codes[1]).status_code == 400
    assert _send(client, off, password=PASSWORD, code=codes[0]).status_code == 401
    assert _send(client, off, password=PASSWORD, code=mfa.code_for(secret)).status_code == 204
    assert _run(_event_count("auth.second_step_changed", email)) == 2
    assert _run(_stored_secret(email)) is None
    client.cookies.clear()
    assert _login(client, email).json()["mfa_enabled"] is False
    # Five passwords in a quarter of an hour, then a pause: no guessing with a stolen session.
    assert _send(client, off, password=PASSWORD, code=codes[2]).status_code == 429


@requires_db
def test_a_new_step_replaces_the_session_of_this_browser(client: TestClient) -> None:  # noqa: F811
    email = _email()
    _signup_and_verify(client, email)
    _login(client, email)
    _, codes = _turn_on(client)
    before = client.cookies.get("edurima_refresh") or ""
    begun = _send(client, "/auth/mfa/start", password=PASSWORD).json()
    assert begun["mfa"] == "verify"
    done = _send(client, "/auth/mfa/verify", mfa_token=begun["mfa_token"], code=codes[0])
    assert done.status_code == 200
    # One device, one place: the older session is gone (#168).
    assert _refresh(client, before).status_code == 401


@requires_db
def test_admins_cannot_turn_it_off(client: TestClient) -> None:  # noqa: F811
    _, codes = _enrol(client, _new_admin(client))
    refused = _send(client, "/auth/mfa/disable", password=PASSWORD, code=codes[0])
    assert (refused.status_code, refused.json()["code"]) == (409, "mfa_state")
    # Without a session there is nothing to begin.
    client.cookies.clear()
    assert _send(client, "/auth/mfa/start", password=PASSWORD).status_code == 401


@requires_db
def test_a_childs_account_has_no_second_step(client: TestClient) -> None:  # noqa: F811
    email = _email()
    _signup_and_verify(client, email)
    _login(client, email)

    async def to_child() -> None:
        engine = create_async_engine(TEST_DATABASE_URL, connect_args=AS_EDURIMA)
        name = f"kid.{uuid4().hex[:10]}"
        async with engine.begin() as conn:
            await conn.execute(
                update(User)
                .where(User.email == email)
                .values(email=None, username=name, school_account=True)
            )
        await engine.dispose()

    _run(to_child())
    refused = _send(client, "/auth/mfa/start", password=PASSWORD)
    assert (refused.status_code, refused.json()["code"]) == (409, "managed_account")
