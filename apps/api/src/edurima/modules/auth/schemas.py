"""Request and response bodies for the auth endpoints.

Validation happens here (lengths, email format) before any business logic.
Password strength beyond length (breached passwords, similarity to the email)
is checked in ``service.validate_password``.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

# NIST SP 800-63B: at least 8 characters; we require 10. Cap length to bound hashing cost.
PasswordField = Field(min_length=10, max_length=128)


class SignupIn(BaseModel):
    """Create an account. A verification email is sent before the account can log in."""

    email: EmailStr
    password: str = PasswordField
    full_name: str = Field(min_length=1, max_length=120)
    locale: Literal["en", "ar"] = "ar"


class LoginIn(BaseModel):
    """Email and password login."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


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


class ProfilePatch(BaseModel):
    """Changes to the caller's own profile; omitted fields stay as they are."""

    full_name: str = Field(default="", min_length=1, max_length=120)
    # Language of emails and notifications (independent of the site language).
    locale: Literal["en", "ar"] = "ar"


class UserOut(BaseModel):
    """The logged-in user's own profile."""

    id: UUID
    email: str
    full_name: str
    locale: str
    role: str
    email_verified: bool


class StatusOut(BaseModel):
    """A simple acknowledgement, identical whether or not the email exists."""

    status: str
