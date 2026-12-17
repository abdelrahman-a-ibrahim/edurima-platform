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
# Audience of the short-lived token between the password step and the code step (#149).
MFA_AUDIENCE = "edurima-mfa"
# Time to type a code, or to scan the QR code and type the first one.
MFA_TOKEN_MINUTES = 10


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
    # True when the session passed the second factor (#149).
    mfa: bool = False


def issue_access_token(
    settings: Settings,
    *,
    user_id: UUID,
    tenant_id: UUID,
    role: str,
    session_id: UUID,
    mfa: bool = False,
) -> str:
    """Sign a short-lived access token for the user (``mfa``: second factor passed)."""
    now = datetime.now(UTC)
    claims = {
        "iss": ISSUER,
        "sub": str(user_id),
        "tid": str(tenant_id),
        "role": role,
        "sid": str(session_id),
        "mfa": mfa,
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
        return AccessClaims(
            UUID(data["sub"]),
            UUID(data["tid"]),
            data["role"],
            UUID(data["sid"]),
            data.get("mfa") is True,
        )
    except (jwt.PyJWTError, ValueError, KeyError):
        return None


@dataclass
class MfaClaims:
    """Verified contents of an MFA token: who passed the password step, and when."""

    user_id: UUID
    tenant_id: UUID


def issue_mfa_token(settings: Settings, *, user_id: UUID, tenant_id: UUID) -> str:
    """Sign the token that proves the password step (good for one login, 10 minutes).

    It has its own audience, so it can never be used as an access token, and an
    access token can never be used in its place.
    """
    now = datetime.now(UTC)
    claims = {
        "iss": ISSUER,
        "aud": MFA_AUDIENCE,
        "sub": str(user_id),
        "tid": str(tenant_id),
        "iat": now,
        "exp": now + timedelta(minutes=MFA_TOKEN_MINUTES),
        "jti": str(new_id()),
    }
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)


def verify_mfa_token(settings: Settings, token: str) -> MfaClaims | None:
    """Return the claims if ``token`` is an authentic, unexpired MFA token."""
    try:
        data = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            issuer=ISSUER,
            audience=MFA_AUDIENCE,
            options={"require": ["exp", "iat", "sub", "tid", "aud"]},
        )
        return MfaClaims(UUID(data["sub"]), UUID(data["tid"]))
    except (jwt.PyJWTError, ValueError, KeyError):
        return None
