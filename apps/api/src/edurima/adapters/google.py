"""Google implementation of the identity provider port (OpenID Connect, #82).

Plain HTTP calls to Google's documented endpoints plus PyJWT (already used for
our own tokens), so no OAuth library is added. The ID token is accepted only
if Google signed it, for our client, for this sign-in (nonce), and it has not
expired.
"""

from typing import Any
from urllib.parse import urlencode

import httpx
import jwt

from edurima.core.identity import ExternalIdentity, IdentityProviderError

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - an address, not a secret
KEYS_URL = "https://www.googleapis.com/oauth2/v3/certs"
# Google documents both spellings of its issuer.
ISSUERS = ["https://accounts.google.com", "accounts.google.com"]

# Google's public keys, kept per process. They rotate every few days; an
# unknown key id triggers a fresh download.
_keys: dict[str, jwt.PyJWK] = {}


class GoogleProvider:
    """Sign-in with Google for one OAuth client."""

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Remember the client; ``transport`` replaces the network in tests."""
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._transport = transport

    def authorize_url(self, *, state: str, nonce: str, code_challenge: str) -> str:
        """See :class:`edurima.core.identity.IdentityProvider`."""
        return f"{AUTHORIZE_URL}?" + urlencode(
            {
                "client_id": self._client_id,
                "redirect_uri": self._redirect_uri,
                "response_type": "code",
                # Only who they are: no access to anything in their Google account.
                "scope": "openid email profile",
                "state": state,
                "nonce": nonce,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
                # Let people with several Google accounts choose.
                "prompt": "select_account",
            }
        )

    async def exchange(self, *, code: str, code_verifier: str, nonce: str) -> ExternalIdentity:
        """See :class:`edurima.core.identity.IdentityProvider`."""
        try:
            async with httpx.AsyncClient(timeout=10, transport=self._transport) as http:
                response = await http.post(
                    TOKEN_URL,
                    data={
                        "grant_type": "authorization_code",
                        "code": code,
                        "code_verifier": code_verifier,
                        "client_id": self._client_id,
                        "client_secret": self._client_secret,
                        "redirect_uri": self._redirect_uri,
                    },
                )
                response.raise_for_status()
                claims = await self._verify(http, response.json()["id_token"], nonce)
            return _identity(claims)
        except (httpx.HTTPError, jwt.PyJWTError, KeyError, TypeError, ValueError) as exc:
            # The type only: the message could contain the code or the token.
            raise IdentityProviderError(type(exc).__name__) from exc

    async def _verify(self, http: httpx.AsyncClient, id_token: str, nonce: str) -> dict[str, Any]:
        """Check the ID token's signature and claims; return the claims."""
        key_id = jwt.get_unverified_header(id_token)["kid"]
        if key_id not in _keys:
            response = await http.get(KEYS_URL)
            response.raise_for_status()
            fresh = {k.key_id: k for k in jwt.PyJWKSet.from_dict(response.json()).keys if k.key_id}
            _keys.clear()
            _keys.update(fresh)
        claims: dict[str, Any] = jwt.decode(
            id_token,
            _keys[key_id].key,
            # Pinned: never let the token choose how it is checked.
            algorithms=["RS256"],
            audience=self._client_id,
            issuer=ISSUERS,
            leeway=30,
            options={"require": ["exp", "iat", "iss", "aud", "sub"]},
        )
        # Ties the token to this browser's sign-in, so a stolen one is useless.
        if claims.get("nonce") != nonce:
            raise ValueError("nonce")
        return claims


def _identity(claims: dict[str, Any]) -> ExternalIdentity:
    """Map verified claims to our own type."""
    email = str(claims["email"])
    verified = claims.get("email_verified") is True
    return ExternalIdentity(
        subject=str(claims["sub"]),
        email=email,
        full_name=str(claims.get("name") or email.split("@", 1)[0])[:120],
        email_verified=verified,
        # Google's own rule for trusting the address: a Gmail mailbox, or a
        # Workspace domain ("hd"). Others may have changed hands since.
        email_authoritative=verified
        and (email.lower().endswith("@gmail.com") or bool(claims.get("hd"))),
    )
