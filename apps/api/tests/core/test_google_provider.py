"""The Google adapter (#82): only an ID token Google signed for us, now, is trusted."""

import json
import time
from collections.abc import Callable
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from edurima.adapters import google
from edurima.core.identity import IdentityProviderError

CLIENT = "client-1.apps.googleusercontent.com"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _claims(**changes: Any) -> dict[str, Any]:
    """Claims of a good ID token, with ``changes``."""
    now = int(time.time())
    return {
        "iss": "https://accounts.google.com",
        "aud": CLIENT,
        "sub": "1001",
        "email": "ahmed@gmail.com",
        "email_verified": True,
        "name": "Ahmed",
        "nonce": "n-1",
        "iat": now,
        "exp": now + 3600,
        **changes,
    }


def _provider(token: str, *, token_status: int = 200) -> google.GoogleProvider:
    """A provider whose Google answers with ``token`` and publishes ``KEY``."""

    def handle(request: httpx.Request) -> httpx.Response:
        if str(request.url) == google.KEYS_URL:
            jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key()))
            return httpx.Response(200, json={"keys": [{**jwk, "kid": "k1", "alg": "RS256"}]})
        # The code exchange proves the browser that started (PKCE) and the client.
        assert b"code_verifier=v-1" in request.content
        return httpx.Response(token_status, json={"id_token": token})

    return google.GoogleProvider(
        client_id=CLIENT,
        client_secret="s",
        redirect_uri="https://api.example.com/auth/google/callback",
        transport=httpx.MockTransport(handle),
    )


def _sign(claims: dict[str, Any], key: Any = KEY, kid: str = "k1") -> str:
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid})


async def _exchange(token: str, **kwargs: Any) -> Any:
    google._keys.clear()
    return await _provider(token, **kwargs).exchange(code="c", code_verifier="v-1", nonce="n-1")


async def test_a_good_token_gives_the_identity() -> None:
    who = await _exchange(_sign(_claims()))
    assert (who.subject, who.email, who.full_name) == ("1001", "ahmed@gmail.com", "Ahmed")
    assert who.email_verified and who.email_authoritative


@pytest.mark.parametrize(
    ("changes", "authoritative"),
    [
        ({"email": "a@company.com", "hd": "company.com"}, True),
        ({"email": "a@yahoo.com"}, False),
        ({"email_verified": False}, False),
    ],
)
async def test_only_mailboxes_google_runs_are_authoritative(
    changes: dict[str, Any], authoritative: bool
) -> None:
    assert (await _exchange(_sign(_claims(**changes)))).email_authoritative is authoritative


@pytest.mark.parametrize(
    "make",
    [
        lambda: _sign(_claims(nonce="another")),
        lambda: _sign(_claims(aud="someone-else")),
        lambda: _sign(_claims(iss="https://evil.example")),
        lambda: _sign(_claims(exp=int(time.time()) - 120)),
        lambda: _sign(_claims(), key=OTHER_KEY),
        lambda: _sign(_claims(), kid="unknown"),
        lambda: jwt.encode(_claims(), "x" * 32, algorithm="HS256", headers={"kid": "k1"}),
        lambda: jwt.encode(_claims(), "", algorithm="none", headers={"kid": "k1"}),
        lambda: "not-a-token",
    ],
    ids=["nonce", "audience", "issuer", "expired", "key", "kid", "hs256", "none", "garbage"],
)
async def test_untrusted_tokens_are_refused(make: Callable[[], str]) -> None:
    with pytest.raises(IdentityProviderError):
        await _exchange(make())


async def test_a_refused_code_is_an_error_without_details() -> None:
    with pytest.raises(IdentityProviderError, match="^HTTPStatusError$"):
        await _exchange("x", token_status=400)


def test_the_authorize_url_asks_for_identity_only() -> None:
    url = httpx.URL(_provider("x").authorize_url(state="s", nonce="n", code_challenge="c"))
    assert url.host == "accounts.google.com"
    assert url.params["scope"] == "openid email profile"
    assert url.params["code_challenge_method"] == "S256"
    assert (url.params["state"], url.params["nonce"]) == ("s", "n")
