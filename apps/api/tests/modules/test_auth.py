"""Auth end to end over HTTP against a real database (#76-#81, #150, #151).

Each test uses unique emails so tests never interfere. Verification and reset
tokens are read from the outbox (what the email would contain).
"""

import asyncio
from collections.abc import Iterator
from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import create_async_engine

from edurima.core.config import DEFAULT_TENANT_ID, Settings
from edurima.core.observability import SHARING_ALERTS
from edurima.core.queue.models import OutboxEvent
from edurima.core.tenants.models import Tenant
from edurima.main import create_app
from edurima.modules.auth import service
from edurima.modules.auth.deps import Principal, require_role
from edurima.modules.auth.models import RefreshToken, User
from edurima.modules.auth.tokens import issue_access_token
from tests.conftest import AGREED, AS_EDURIMA, TEST_DATABASE_URL, requires_db

pytestmark = requires_db

PASSWORD = "Very-Strong-Pass-2027!"


def _run(coro: Any) -> Any:
    """Run an async DB helper from a sync test."""
    return asyncio.run(coro)


async def _ensure_default_tenant() -> None:
    engine = create_async_engine(TEST_DATABASE_URL, connect_args=AS_EDURIMA)
    async with engine.begin() as conn:
        exists = await conn.scalar(select(Tenant.id).where(Tenant.id == DEFAULT_TENANT_ID))
        if not exists:
            await conn.execute(
                Tenant.__table__.insert().values(
                    id=DEFAULT_TENANT_ID,
                    name="Edurima",
                    slug="edurima",
                    default_locale="ar",
                    default_currency="EGP",
                    branding={},
                )
            )
    await engine.dispose()


async def _latest_token(topic: str, email: str) -> str | None:
    """Return the token in the newest outbox event for ``email`` (None if none)."""
    engine = create_async_engine(TEST_DATABASE_URL, connect_args=AS_EDURIMA)
    async with engine.connect() as conn:
        payload = await conn.scalar(
            select(OutboxEvent.payload)
            .where(OutboxEvent.topic == topic, OutboxEvent.payload["email"].astext == email)
            .order_by(OutboxEvent.id.desc())
            .limit(1)
        )
    await engine.dispose()
    return payload["token"] if payload else None


@pytest.fixture
def auth_settings(settings: Settings) -> Settings:
    # Plain-HTTP test client, no calls to the real HIBP API, and a fresh in-memory
    # rate-limit store per app so limits don't leak between tests (the shared
    # Valkey limiter has its own tests in tests/core/test_cache.py).
    return settings.model_copy(
        update={"cookie_secure": False, "hibp_enabled": False, "redis_url": None}
    )


@pytest.fixture
def client(auth_settings: Settings) -> Iterator[TestClient]:
    _run(_ensure_default_tenant())
    app = create_app(auth_settings)

    # A test-only admin route to check role enforcement.
    @app.get("/test/admin-only")
    async def admin_only(p: Principal = Depends(require_role("admin"))) -> dict[str, str]:  # noqa: B008
        return {"role": p.role}

    with TestClient(app) as c:
        yield c


def _email() -> str:
    return f"student-{uuid4().hex[:10]}@example.com"


def _signup_and_verify(client: TestClient, email: str) -> None:
    assert (
        client.post(
            "/auth/signup",
            json={
                "terms": AGREED,
                "email": email,
                "password": PASSWORD,
                "full_name": "Ahmed",
                "old_enough": True,
            },
        ).status_code
        == 202
    )
    token = _run(_latest_token("auth.verification_requested", email))
    assert client.post("/auth/verify", json={"token": token}).status_code == 200


def _login(client: TestClient, email: str, password: str = PASSWORD) -> Any:
    return client.post("/auth/login", json={"email": email, "password": password})


# --- Sign-up and verification ------------------------------------------------------
def test_signup_sends_verification_and_blocks_login_until_verified(client: TestClient) -> None:
    email = _email()
    r = client.post(
        "/auth/signup",
        json={
            "terms": AGREED,
            "email": email,
            "password": PASSWORD,
            "full_name": "Ahmed",
            "locale": "en",
            "old_enough": True,
        },
    )
    assert r.status_code == 202 and r.json() == {"status": "accepted"}

    # Correct password, but the email isn't verified yet.
    assert _login(client, email).json()["code"] == "email_not_verified"

    # The emailed token verifies the account, exactly once.
    token = _run(_latest_token("auth.verification_requested", email))
    assert client.post("/auth/verify", json={"token": token}).json()["email_verified"] is True
    assert client.post("/auth/verify", json={"token": token}).json()["code"] == "invalid_token"
    assert _login(client, email).status_code == 200


def test_signup_does_not_reveal_existing_accounts(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    # Same response for an existing verified account; nothing new is emailed.
    before = _run(_latest_token("auth.verification_requested", email))
    r = client.post(
        "/auth/signup",
        json={
            "terms": AGREED,
            "email": email.upper(),
            "password": PASSWORD,
            "full_name": "Someone else",
            "old_enough": True,
        },
    )
    assert r.status_code == 202 and r.json() == {"status": "accepted"}
    assert _run(_latest_token("auth.verification_requested", email)) == before


def test_password_containing_email_is_rejected(client: TestClient) -> None:
    r = client.post(
        "/auth/signup",
        json={
            "terms": AGREED,
            "email": "ahmedsalah@example.com",
            "password": "ahmedsalah-2027",
            "full_name": "A",
            "old_enough": True,
        },
    )
    assert r.status_code == 422 and r.json()["reason"] == "similar_to_email"


def test_short_password_is_rejected(client: TestClient) -> None:
    # ASVS 2.1.1: 11 characters is refused, 12 is the minimum (#250).
    for password in ("short", "Kettle-Orb1"):
        r = client.post(
            "/auth/signup",
            json={
                "terms": AGREED,
                "email": _email(),
                "password": password,
                "full_name": "A",
                "old_enough": True,
            },
        )
        assert r.status_code == 422 and r.json()["code"] == "validation_error"
    r = client.post(
        "/auth/signup",
        json={
            "terms": AGREED,
            "email": _email(),
            "password": "Kettle-Orb17",
            "full_name": "A",
            "old_enough": True,
        },
    )
    assert r.status_code == 202


def test_breached_password_is_rejected(
    auth_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _run(_ensure_default_tenant())

    async def always_breached(password: str, *, timeout: float = 2.0) -> bool:
        return True

    monkeypatch.setattr(service, "is_breached", always_breached)
    app = create_app(auth_settings.model_copy(update={"hibp_enabled": True}))
    with TestClient(app) as c:
        r = c.post(
            "/auth/signup",
            json={
                "terms": AGREED,
                "email": _email(),
                "password": PASSWORD,
                "full_name": "A",
                "old_enough": True,
            },
        )
    assert r.status_code == 422 and r.json()["reason"] == "breached"


# --- Login, cookies, CSRF, roles -----------------------------------------------------
def test_wrong_password_and_unknown_email_look_identical(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    wrong = _login(client, email, "Wrong-Password-123")
    unknown = _login(client, _email())
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["code"] == unknown.json()["code"] == "invalid_credentials"


def test_login_sets_secure_cookie_set_and_me_works(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    r = _login(client, email)
    cookies = r.headers.get_list("set-cookie")
    access = next(c for c in cookies if c.startswith("edurima_access="))
    refresh = next(c for c in cookies if c.startswith("edurima_refresh="))
    csrf = next(c for c in cookies if c.startswith("edurima_csrf="))
    # Tokens are invisible to JavaScript; the refresh token is only sent to /auth.
    assert "HttpOnly" in access and "HttpOnly" in refresh and "HttpOnly" not in csrf
    assert "Path=/auth" in refresh and "SameSite=lax" in access
    assert client.get("/me").json()["email"] == email


def test_state_changing_request_needs_csrf_header(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    _login(client, email)
    # Cookie alone (what a forged cross-site request would carry) is refused.
    assert client.post("/auth/logout-all").json()["reason"] == "csrf"
    # With the header copied from the CSRF cookie, it works.
    csrf = client.cookies.get("edurima_csrf")
    assert client.post("/auth/logout-all", headers={"X-CSRF-Token": csrf}).status_code == 204


def test_bearer_token_and_roles(client: TestClient, auth_settings: Settings) -> None:
    email = _email()
    _signup_and_verify(client, email)
    user_id = _login(client, email).json()["id"]
    client.cookies.clear()
    # Students can't reach admin routes; admins can.
    student = issue_access_token(
        auth_settings,
        user_id=uuid4(),
        tenant_id=DEFAULT_TENANT_ID,
        role="student",
        session_id=uuid4(),
    )
    admin = issue_access_token(
        auth_settings,
        user_id=uuid4(),
        tenant_id=DEFAULT_TENANT_ID,
        role="admin",
        session_id=uuid4(),
        mfa=True,
    )
    # An admin token without the second factor is not a valid login at all (#149).
    admin_without_mfa = issue_access_token(
        auth_settings,
        user_id=uuid4(),
        tenant_id=DEFAULT_TENANT_ID,
        role="admin",
        session_id=uuid4(),
    )
    assert (
        client.get("/test/admin-only", headers={"Authorization": f"Bearer {student}"}).status_code
        == 403
    )
    assert (
        client.get("/test/admin-only", headers={"Authorization": f"Bearer {admin}"}).status_code
        == 200
    )
    no_mfa = {"Authorization": f"Bearer {admin_without_mfa}"}
    assert client.get("/test/admin-only", headers=no_mfa).status_code == 401
    assert user_id


def test_token_from_another_tenant_is_rejected(client: TestClient, auth_settings: Settings) -> None:
    foreign = issue_access_token(
        auth_settings,
        user_id=uuid4(),
        tenant_id=uuid4(),
        role="admin",
        session_id=uuid4(),
        mfa=True,
    )
    assert (
        client.get("/test/admin-only", headers={"Authorization": f"Bearer {foreign}"}).status_code
        == 401
    )


def test_tampered_token_is_rejected(client: TestClient, auth_settings: Settings) -> None:
    token = issue_access_token(
        auth_settings,
        user_id=uuid4(),
        tenant_id=DEFAULT_TENANT_ID,
        role="student",
        session_id=uuid4(),
    )
    tampered = token[:-4] + ("AAAA" if not token.endswith("AAAA") else "BBBB")
    assert client.get("/me", headers={"Authorization": f"Bearer {tampered}"}).status_code == 401


# --- Refresh rotation and reuse detection ---------------------------------------------
def _cookie_from(response: Any, name: str) -> str:
    """Read a cookie value from a response's Set-Cookie headers."""
    header = next(c for c in response.headers.get_list("set-cookie") if c.startswith(f"{name}="))
    return str(header.split(";", 1)[0].split("=", 1)[1])


def _refresh(client: TestClient, token: str) -> Any:
    """Call /auth/refresh with exactly this refresh token (bypassing the cookie jar)."""
    client.cookies.clear()
    return client.post("/auth/refresh", headers={"Cookie": f"edurima_refresh={token}"})


def test_refresh_rotates_and_replay_revokes_the_session(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "REFRESH_REUSE_GRACE", timedelta(0))
    email = _email()
    _signup_and_verify(client, email)
    first = _cookie_from(_login(client, email), "edurima_refresh")

    # Normal rotation: a new refresh token replaces the old one.
    rotated = _refresh(client, first)
    assert rotated.status_code == 200
    second = _cookie_from(rotated, "edurima_refresh")
    assert second != first

    # An attacker replays the stolen first token: rejected, and the whole session dies...
    assert _refresh(client, first).status_code == 401
    # ...so even the legitimate newest token stops working.
    assert _refresh(client, second).status_code == 401


def test_concurrent_tab_refresh_is_not_treated_as_theft(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    first = _cookie_from(_login(client, email), "edurima_refresh")
    rotated = _refresh(client, first)
    assert rotated.status_code == 200
    second = _cookie_from(rotated, "edurima_refresh")
    # Another tab used the same token a moment later: rejected, but no revocation.
    assert _refresh(client, first).status_code == 401
    assert _refresh(client, second).status_code == 200


def test_logout_ends_the_session(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    token = _cookie_from(_login(client, email), "edurima_refresh")
    assert client.post("/auth/logout").status_code == 204
    assert _refresh(client, token).status_code == 401


# --- Password reset ---------------------------------------------------------------------
def test_password_reset_flow_signs_out_everywhere(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    old_refresh = _cookie_from(_login(client, email), "edurima_refresh")

    assert client.post("/auth/password-reset", json={"email": email}).status_code == 202
    token = _run(_latest_token("auth.password_reset_requested", email))
    new_password = "Another-Strong-Pass-2028!"
    r = client.post(
        "/auth/password-reset/confirm", json={"token": token, "new_password": new_password}
    )
    assert r.status_code == 204

    # Old sessions are gone, the old password fails, the new one works, the link is used up.
    assert _refresh(client, old_refresh).status_code == 401
    assert _login(client, email).status_code == 401
    assert _login(client, email, new_password).status_code == 200
    again = client.post(
        "/auth/password-reset/confirm", json={"token": token, "new_password": new_password}
    )
    assert again.json()["code"] == "invalid_token"


async def _event_count(topic: str, email: str) -> int:
    """Count outbox events of ``topic`` for ``email``."""
    engine = create_async_engine(TEST_DATABASE_URL, connect_args=AS_EDURIMA)
    async with engine.connect() as conn:
        rows = await conn.scalars(
            select(OutboxEvent.id).where(
                OutboxEvent.topic == topic, OutboxEvent.payload["email"].astext == email
            )
        )
        count = len(rows.all())
    await engine.dispose()
    return count


def _change(client: TestClient, current: str, new: str) -> Any:
    """Call the change-password endpoint with the CSRF header from the cookie jar."""
    return client.post(
        "/auth/password/change",
        json={"current_password": current, "new_password": new},
        headers={"X-CSRF-Token": client.cookies.get("edurima_csrf") or ""},
    )


def test_change_password_keeps_this_session_and_ends_the_others(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    other_device = _cookie_from(_login(client, email), "edurima_refresh")
    this_device = _cookie_from(_login(client, email), "edurima_refresh")

    new_password = "Fresh-Kettle-Orbit-2029"
    assert _change(client, PASSWORD, new_password).status_code == 204

    # The other device is signed out; this one keeps working.
    assert _refresh(client, other_device).status_code == 401
    assert _refresh(client, this_device).status_code == 200
    # Only the new password logs in, and the owner gets a "password changed" email.
    assert _login(client, email).status_code == 401
    assert _login(client, email, new_password).status_code == 200
    assert _run(_event_count("auth.password_changed", email)) == 1


def test_change_password_needs_the_current_password(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    _login(client, email)
    wrong = _change(client, "Not-My-Password-123", "Fresh-Kettle-Orbit-2029")
    # 400, not 401: the session is fine, only the password is wrong.
    assert wrong.status_code == 400 and wrong.json()["code"] == "wrong_password"
    # The same strength rules as sign-up apply to the new password.
    weak = _change(client, PASSWORD, f"{email.split('@')[0]}-Pass-99")
    assert weak.json()["reason"] == "similar_to_email"
    assert _change(client, PASSWORD, "short").status_code == 422
    assert _run(_event_count("auth.password_changed", email)) == 0


def test_change_password_requires_login_and_csrf(client: TestClient) -> None:
    body = {"current_password": PASSWORD, "new_password": "Fresh-Kettle-Orbit-2029"}
    assert client.post("/auth/password/change", json=body).status_code == 401
    email = _email()
    _signup_and_verify(client, email)
    _login(client, email)
    assert client.post("/auth/password/change", json=body).json()["reason"] == "csrf"


def test_change_password_guesses_are_rate_limited(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    _login(client, email)
    statuses = [
        _change(client, "Wrong-Guess-1234", "Fresh-Kettle-Orbit-2029").status_code for _ in range(6)
    ]
    assert statuses == [400] * 5 + [429]


def test_password_reset_sends_password_changed_email(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    client.post("/auth/password-reset", json={"email": email})
    token = _run(_latest_token("auth.password_reset_requested", email))
    r = client.post(
        "/auth/password-reset/confirm",
        json={"token": token, "new_password": "Fresh-Kettle-Orbit-2029"},
    )
    assert r.status_code == 204
    assert _run(_event_count("auth.password_changed", email)) == 1


def test_password_reset_for_unknown_email_reveals_nothing(client: TestClient) -> None:
    email = _email()
    r = client.post("/auth/password-reset", json={"email": email})
    assert r.status_code == 202 and r.json() == {"status": "accepted"}
    assert _run(_latest_token("auth.password_reset_requested", email)) is None


# --- Rate limiting ---------------------------------------------------------------------
def test_login_attempts_are_rate_limited_per_email(client: TestClient) -> None:
    email = _email()
    statuses = [_login(client, email, "Wrong-Password-123").status_code for _ in range(6)]
    assert statuses[:5] == [401] * 5
    last = _login(client, email, "Wrong-Password-123")
    assert last.status_code == 429 and int(last.headers["Retry-After"]) > 0


# --- Device limit and account sharing (#168) ------------------------------------------
def _device_login(client: TestClient, email: str, **extra: Any) -> Any:
    """Log in as a fresh device: no cookies from earlier logins are sent."""
    client.cookies.clear()
    return client.post("/auth/login", json={"email": email, "password": PASSWORD, **extra})


def test_third_device_is_refused_with_a_clear_reason(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    assert _device_login(client, email).status_code == 200
    assert _device_login(client, email).status_code == 200
    third = _device_login(client, email)
    assert third.status_code == 409
    assert third.json()["code"] == "device_limit"
    assert third.json()["max_devices"] == 2


def test_sign_out_oldest_makes_room_and_ends_that_session(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    oldest = _cookie_from(_device_login(client, email), "edurima_refresh")
    newer = _cookie_from(_device_login(client, email), "edurima_refresh")
    assert _device_login(client, email, sign_out_oldest=True).status_code == 200
    # The least recently used device is signed out; the other one keeps working.
    assert _refresh(client, oldest).status_code == 401
    assert _refresh(client, newer).status_code == 200


def test_signing_in_again_on_the_same_browser_uses_no_extra_slot(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    assert _device_login(client, email).status_code == 200
    # The same browser (cookie still set) signs in twice more: still one session.
    for _ in range(2):
        assert _login(client, email).status_code == 200
    # So a second device still fits, and only a third is refused.
    assert _device_login(client, email).status_code == 200
    assert _device_login(client, email).status_code == 409


def test_a_logged_out_device_frees_its_slot(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    _device_login(client, email)
    _device_login(client, email)
    assert client.post("/auth/logout").status_code == 204
    assert _device_login(client, email).status_code == 200


async def _set_role(email: str, role: str) -> None:
    engine = create_async_engine(TEST_DATABASE_URL, connect_args=AS_EDURIMA)
    async with engine.begin() as conn:
        await conn.execute(update(User).where(User.email == email).values(role=role))
    await engine.dispose()


def test_staff_are_not_device_limited(client: TestClient) -> None:
    email = _email()
    _signup_and_verify(client, email)
    _run(_set_role(email, "instructor"))
    # Staff go to the second factor every time; never refused for devices.
    for _ in range(3):
        response = _device_login(client, email)
        assert response.status_code == 200 and "mfa" in response.json()


async def _countries(email: str) -> set[str | None]:
    engine = create_async_engine(TEST_DATABASE_URL, connect_args=AS_EDURIMA)
    async with engine.connect() as conn:
        rows = await conn.scalars(
            select(RefreshToken.country)
            .join(User, User.id == RefreshToken.user_id)
            .where(User.email == email)
        )
        countries = set(rows)
    await engine.dispose()
    return countries


def test_logins_from_many_countries_raise_a_sharing_alert(auth_settings: Settings) -> None:
    _run(_ensure_default_tenant())
    settings = auth_settings.model_copy(
        update={"trust_proxy_headers": True, "sharing_alert_countries": 2}
    )
    with TestClient(create_app(settings)) as c:
        email = _email()
        _signup_and_verify(c, email)
        before = SHARING_ALERTS._value.get()
        c.cookies.clear()
        c.post(
            "/auth/login",
            json={"email": email, "password": PASSWORD},
            headers={"cf-ipcountry": "EG", "cf-connecting-ip": "203.0.113.1"},
        )
        assert SHARING_ALERTS._value.get() == before
        c.cookies.clear()
        c.post(
            "/auth/login",
            json={"email": email, "password": PASSWORD},
            headers={"cf-ipcountry": "SA", "cf-connecting-ip": "203.0.113.2"},
        )
        assert SHARING_ALERTS._value.get() == before + 1
        assert _run(_countries(email)) == {"EG", "SA"}
