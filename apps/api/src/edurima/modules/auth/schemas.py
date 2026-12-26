"""Request and response bodies for the auth endpoints.

Validation happens here (lengths, email format) before any business logic.
Password strength beyond length (breached passwords, similarity to the email)
is checked in ``service.validate_password``.
"""

import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, EmailStr, Field, TypeAdapter

from edurima.modules.terms.service import TermsIn

# OWASP ASVS 2.1.1 (L2): at least 12 characters (#250). Existing shorter passwords
# still log in; the rule applies when a password is set. Cap length to bound hashing cost.
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128
PasswordField = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)


# A child's login name (#373). It has no "@", so it can never be taken for an email.
USERNAME = re.compile(r"[a-z0-9][a-z0-9._-]{2,29}")
_email = TypeAdapter(EmailStr)


def _login_name(value: str) -> str:
    """An email, or the username of a child's account."""
    value = value.strip()
    if "@" in value:
        return _email.validate_python(value)
    if not USERNAME.fullmatch(value.lower()):
        raise ValueError("not an email or a username")
    return value.lower()


class SignupIn(BaseModel):
    """Create an account. A verification email is sent before the account can log in."""

    email: EmailStr
    password: str = PasswordField
    full_name: str = Field(min_length=1, max_length=120)
    locale: Literal["en", "ar"] = "ar"
    # The person says they are old enough to sign up alone (#373); younger
    # students get their account from a guardian.
    old_enough: Literal[True]
    # They agree to the terms and the privacy policy (#486).
    terms: TermsIn


class LoginIn(BaseModel):
    """Password login with an email, or with a child's username (#373)."""

    email: Annotated[str, Field(max_length=254), AfterValidator(_login_name)]
    password: str = Field(min_length=1, max_length=128)
    # At the device limit: end the least recently used session to make room (#168).
    sign_out_oldest: bool = False
    # "Log in as an instructor" was chosen: other accounts are refused (#482).
    as_instructor: bool = False


class EmailIn(BaseModel):
    """A request that needs only an email (resend verification, forgot password)."""

    email: EmailStr


class TokenIn(BaseModel):
    """A one-time token from an email link."""

    token: str = Field(min_length=10, max_length=200)


class ResetConfirmIn(BaseModel):
    """Set a new password using a reset token."""

    token: str = Field(min_length=10, max_length=200)
    new_password: str = PasswordField


class PasswordChangeIn(BaseModel):
    """Change the password while logged in (#251): proves the current one first."""

    # Only an upper bound: older passwords may be shorter than today's minimum.
    current_password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)
    new_password: str = PasswordField


class AccountDeleteIn(BaseModel):
    """Delete my account (#159): the password again, so an open session alone can't."""

    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class ProfilePatch(BaseModel):
    """Changes to the caller's own profile; omitted fields stay as they are."""

    full_name: str = Field(default="", min_length=1, max_length=120)
    # Language of emails and notifications (independent of the site language).
    locale: Literal["en", "ar"] = "ar"


class UserOut(BaseModel):
    """The logged-in user's own profile."""

    id: UUID
    # Null for a child's account, which has a username (#373).
    email: str | None
    username: str | None
    # A guardian owns this account: they change its name and password, and delete it.
    managed: bool
    full_name: str
    locale: str
    role: str
    email_verified: bool
    # Two-step sign-in is on for this account (#149).
    mfa_enabled: bool
    # False for an account created with Google that never set a password (#82).
    has_password: bool


class SignInMethodsOut(BaseModel):
    """Ways to sign in besides email and password."""

    google: bool


class MfaChallengeOut(BaseModel):
    """Login answer when a second factor is needed (no session cookies yet, #149).

    ``mfa`` is "verify" (ask for a code) or "setup" (set up an authenticator first).
    Send ``mfa_token`` to the ``/auth/mfa/*`` endpoints within 10 minutes.
    """

    mfa: Literal["verify", "setup"]
    mfa_token: str


class MfaTokenIn(BaseModel):
    """The token from the password step."""

    mfa_token: str = Field(min_length=20, max_length=1000)


class MfaCodeIn(MfaTokenIn):
    """A 6-digit authenticator code, or a recovery code (``XXXX-XXXX-XXXX-XXXX``)."""

    code: str = Field(min_length=6, max_length=32)


class MfaStartIn(BaseModel):
    """The password again, to begin the second step while logged in (#402)."""

    password: str = Field(min_length=1, max_length=128)


class EmailChangeIn(BaseModel):
    """The new address, with the password again (#435)."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class MfaDisableIn(MfaStartIn):
    """Both proofs, to turn the second step off."""

    code: str = Field(min_length=6, max_length=32)


class MfaSetupOut(BaseModel):
    """What the setup screen shows: a QR code, and the secret to type by hand."""

    secret: str
    otpauth_uri: str
    # An SVG image as a ``data:`` URI, for <img src>.
    qr_svg: str


class MfaEnabledOut(BaseModel):
    """MFA is on and the user is logged in; recovery codes are shown only this once."""

    user: UserOut
    recovery_codes: list[str]


class SignInOut(BaseModel):
    """One place where the account is signed in (#468)."""

    # Names the session, opens nothing.
    id: UUID
    # Names such as "Chrome" and "Windows"; null when the browser doesn't say.
    browser: str | None
    system: str | None
    # Two-letter code; null when unknown.
    country: str | None
    first_used_at: datetime
    last_used_at: datetime
    # The session that asks.
    current: bool


class StatusOut(BaseModel):
    """A simple acknowledgement, identical whether or not the email exists."""

    status: str
