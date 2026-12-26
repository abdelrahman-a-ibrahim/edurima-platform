"""Sign in with Google over HTTP (#82), with a stand-in for Google itself."""

import asyncio
from collections.abc import Iterator
from dataclasses import replace
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import create_async_engine

from edurima.core.config import Settings
from edurima.core.identity import ExternalIdentity, IdentityProviderError
from edurima.main import create_app
from edurima.modules.auth import google
from edurima.modules.auth import router as auth_router
from edurima.modules.auth.models import User
from tests.conftest import AGREED, AS_EDURIMA, TEST_DATABASE_URL, requires_db
from tests.modules.test_auth import PASSWORD, _ensure_default_tenant, _signup_and_verify

pytestmark = requires_db


class FakeGoogle:
    """Answers with ``identity``; remembers the nonce the browser was sent with."""

    def __init__(self) -> None:
        self.identity = ExternalIdentity("", "", "Ahmed Google", True, True)
        self.fails = False
        self.sent: dict[str, str] = {}

    def authorize_url(self, *, state: str, nonce: str, code_challenge: str) -> str:
        self.sent = {"nonce": nonce, "challenge": code_challenge}
        return f"https://accounts.google.com/x?state={state}"

    async def exchange(self, *, code: str, code_verifier: str, nonce: str) -> ExternalIdentity:
        # The values from the cookie are the ones this browser started with.
        assert google.code_challenge(code_verifier) == self.sent["challenge"]
        assert nonce == self.sent["nonce"]
        if self.fails:
            raise IdentityProviderError("InvalidSignatureError")
        return self.identity


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeGoogle:
    provider = FakeGoogle()
    monkeypatch.setattr(auth_router, "create_google_provider", lambda _: provider)
    return provider


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    asyncio.run(_ensure_default_tenant())
    configured = settings.model_copy(
        update={
            "cookie_secure": False,
            "hibp_enabled": False,
            "redis_url": None,
            "google_client_id": "id",
            "google_client_secret": SecretStr("secret"),
        }
    )
    with TestClient(create_app(configured), follow_redirects=False) as c:
        yield c


def _person(**changes: Any) -> ExternalIdentity:
    """A new Google account with a Gmail address."""
    sub = uuid4().hex
    return replace(ExternalIdentity(sub, f"g-{sub[:10]}@gmail.com", "Ahmed", True, True), **changes)


def _start(client: TestClient, **params: Any) -> str:
    """Press the button; returns the state Google would send back."""
    response = client.get("/auth/google/start", params={"locale": "en", **params})
    assert response.status_code == 303
    return parse_qs(urlsplit(response.headers["location"]).query)["state"][0]


def _finish(client: TestClient, state: str, **params: Any) -> str:
    """Come back from Google; returns the web page the browser lands on."""
    response = client.get("/auth/google/callback", params={"state": state, "code": "c", **params})
    assert response.status_code == 303
    page = response.headers["location"].removeprefix("http://localhost:3000")
    # A refusal also remembers the page to return to.
    if "?google=" in page:
        page, _, kept = page.partition("&next=")
        assert kept == ("" if page.endswith("_expired") else "%2Fen%2Fdashboard")
    return page


def _sign_in(client: TestClient, **params: Any) -> str:
    return _finish(client, _start(client, **params))


def _db(statement: Any) -> Any:
    """Run one statement; returns the first row of a select."""

    async def go() -> Any:
        engine = create_async_engine(TEST_DATABASE_URL, connect_args=AS_EDURIMA)
        async with engine.begin() as conn:
            result = await conn.execute(statement)
            row = result.first() if result.returns_rows else None
        await engine.dispose()
        return row

    return asyncio.run(go())


def test_a_new_student_gets_a_verified_account_and_comes_back_to_it(
    client: TestClient, fake: FakeGoogle
) -> None:
    fake.identity = _person()
    assert _sign_in(client, next="/en/checkout/abc?x=1") == "/en/checkout/abc?x=1"
    me = client.get("/me").json()
    assert (me["email"], me["role"]) == (fake.identity.email, "student")
    assert me["email_verified"] and not me["has_password"]

    # Again, after the person changed their Google email: the same account.
    client.cookies.clear()
    fake.identity = replace(fake.identity, email=f"new-{uuid4().hex[:8]}@gmail.com")
    assert _sign_in(client) == "/en/dashboard"
    assert client.get("/me").json()["id"] == me["id"]


def test_an_account_with_the_same_email_is_linked_and_keeps_its_password(
    client: TestClient, fake: FakeGoogle
) -> None:
    fake.identity = _person()
    _signup_and_verify(client, fake.identity.email)
    assert _sign_in(client) == "/en/dashboard"
    assert client.get("/me").json()["has_password"]
    body = {"email": fake.identity.email, "password": PASSWORD}
    assert client.post("/auth/login", json=body).status_code == 200


def test_linking_an_unverified_account_kills_the_password_set_before(
    client: TestClient, fake: FakeGoogle
) -> None:
    # An attacker signs up with the victim's email and waits.
    fake.identity = _person()
    body = {"email": fake.identity.email, "password": PASSWORD}
    assert (
        client.post(
            "/auth/signup", json={"terms": AGREED, **body, "full_name": "X", "old_enough": True}
        ).status_code
        == 202
    )
    assert _sign_in(client) == "/en/dashboard"
    client.cookies.clear()
    assert client.post("/auth/login", json=body).json()["code"] == "invalid_credentials"


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"email_verified": False, "email_authoritative": False}, "google_email"),
        ({"email_authoritative": False}, "google_link"),
    ],
)
def test_an_email_google_cannot_vouch_for_never_opens_an_account(
    client: TestClient, fake: FakeGoogle, changes: dict[str, Any], code: str
) -> None:
    fake.identity = _person(**changes)
    _signup_and_verify(client, fake.identity.email)
    assert _sign_in(client) == f"/en/login?google={code}"
    assert client.get("/me").status_code == 401


def test_a_linked_account_does_not_move_to_another_google_account(
    client: TestClient, fake: FakeGoogle
) -> None:
    fake.identity = _person()
    _sign_in(client)
    client.cookies.clear()
    fake.identity = replace(fake.identity, subject=uuid4().hex)
    assert _sign_in(client) == "/en/login?google=google_link"


@pytest.mark.parametrize("role", ["admin", "instructor"])
def test_staff_are_refused_and_not_linked(client: TestClient, fake: FakeGoogle, role: str) -> None:
    fake.identity = _person()
    _signup_and_verify(client, fake.identity.email)
    _db(update(User).where(User.email == fake.identity.email).values(role=role))
    assert _sign_in(client) == "/en/login?google=google_staff"
    assert "edurima_access" not in client.cookies
    assert _db(select(User.google_sub).where(User.email == fake.identity.email))[0] is None


def test_a_disabled_account_is_refused(client: TestClient, fake: FakeGoogle) -> None:
    fake.identity = _person()
    _sign_in(client)
    client.cookies.clear()
    _db(update(User).where(User.google_sub == fake.identity.subject).values(is_active=False))
    assert _sign_in(client) == "/en/login?google=account_disabled"


def test_state_must_match_the_browser_and_works_once(client: TestClient, fake: FakeGoogle) -> None:
    fake.identity = _person()
    state = _start(client)
    # Another state: a link prepared by an attacker with their own code.
    assert _finish(client, "other") == "/ar/login?google=google_expired"
    # The refusal used up the cookie.
    assert _finish(client, state) == "/ar/login?google=google_expired"
    assert client.get("/me").status_code == 401


def test_cancelling_and_failing_explain_themselves(client: TestClient, fake: FakeGoogle) -> None:
    state = _start(client)
    assert _finish(client, state, error="access_denied") == "/en/login?google=google_cancelled"
    fake.fails = True
    assert _sign_in(client) == "/en/login?google=google_failed"


def test_the_device_limit_applies(client: TestClient, fake: FakeGoogle) -> None:
    fake.identity = _person()
    for _ in range(2):
        assert _sign_in(client) == "/en/dashboard"
        client.cookies.clear()
    assert _sign_in(client) == "/en/login?google=device_limit"
    assert _sign_in(client, sign_out_oldest=True) == "/en/dashboard"


@pytest.mark.parametrize(
    "path",
    ["https://evil.example", "//evil.example", "/en/\\evil", "/ar/x", "/en/a\nb", "/enx", None],
)
def test_the_page_afterwards_stays_on_our_site(path: str | None) -> None:
    assert google.safe_next(path, "en") == "/en/dashboard"


def test_without_a_client_the_feature_is_off(settings: Settings) -> None:
    app = create_app(settings.model_copy(update={"redis_url": None}))
    with TestClient(app, follow_redirects=False) as c:
        assert c.get("/auth/methods").json() == {"google": False}
        assert c.get("/auth/google/start").status_code == 404
        assert c.get("/auth/google/callback").status_code == 404
