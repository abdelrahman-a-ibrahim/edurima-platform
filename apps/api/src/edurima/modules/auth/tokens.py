"""Token primitives: opaque random tokens and signed access tokens (JWT).

- Opaque tokens (refresh, email verification, password reset) are random
  32-byte values. Only their SHA-256 hash is stored, so a database leak does not
  expose usable tokens.
- Access tokens are short-lived JWTs (HS256) carrying user id, tenant, role and
  session (family) id. They are verified without a database lookup, which keeps
  every API replica stateless and fast.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from edurima.core.config import Settings
from edurima.core.ids import new_id

JWT_ALGORITHM = "HS256"
ISSUER = "edurima-api"


def new_opaque_token() -> str:
    """Return a new URL-safe random token (256 bits of entropy)."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Return the hex SHA-256 of ``token`` (what the database stores)."""
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass
class AccessClaims:
    """Verified contents of an access token."""

    user_id: UUID
    tenant_id: UUID
    role: str
    session_id: UUID


def issue_access_token(
    settings: Settings, *, user_id: UUID, tenant_id: UUID, role: str, session_id: UUID
) -> str:
    """Sign a short-lived access token for the user."""
    now = datetime.now(UTC)
    claims = {
        "iss": ISSUER,
        "sub": str(user_id),
        "tid": str(tenant_id),
        "role": role,
        "sid": str(session_id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
        "jti": str(new_id()),
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)


def verify_access_token(settings: Settings, token: str) -> AccessClaims | None:
    """Return the claims if ``token`` is authentic and unexpired, else None."""
    try:
        # Pin the algorithm and issuer: never accept "none" or foreign tokens.
        data = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            issuer=ISSUER,
            options={"require": ["exp", "iat", "sub", "tid", "role", "sid"]},
        )
        return AccessClaims(UUID(data["sub"]), UUID(data["tid"]), data["role"], UUID(data["sid"]))
    except (jwt.PyJWTError, ValueError, KeyError):
        return None
