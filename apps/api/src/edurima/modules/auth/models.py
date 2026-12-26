"""User accounts, one-time tokens and refresh tokens.

A user belongs to one tenant; the same email can exist in two different
academies. Emails are case-insensitive. Passwords are stored only as argon2id
hashes (``password_hash`` is empty for Google-only accounts).

A guardian can own the accounts of their children (#373): those have a username
instead of an email, and everything we would email them goes to the guardian. A
school can own its students' accounts (#382): nobody is emailed about those.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import CaseInsensitiveText, one_of

ROLES = ("student", "instructor", "admin")
# Roles that can't log in without a second factor (#149).
PRIVILEGED_ROLES = frozenset({"instructor", "admin"})


class User(IdMixin, TimestampMixin, TenantMixin, Base):
    """A person who can log in: student, instructor or admin."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("tenant_id", "email"),
        UniqueConstraint("tenant_id", "google_sub"),
        UniqueConstraint("tenant_id", "username"),
        # Somebody answers for every account: the person, their guardian or their school.
        CheckConstraint(
            "email IS NOT NULL OR "
            "(username IS NOT NULL AND (guardian_id IS NOT NULL OR school_account))",
            name="reachable",
        ),
        one_of("role", ROLES, "role"),
        one_of("locale", ("en", "ar"), "locale"),
    )

    # None for a child's or a school's account, which has a username (#373, #382).
    email: Mapped[str | None] = mapped_column(CaseInsensitiveText)
    username: Mapped[str | None] = mapped_column(CaseInsensitiveText)
    guardian_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    # Made by a school for one of its students, who has no email here (#382).
    # Which school is in ``organisations``.
    school_account: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # No login until the guardian agrees; set and cleared by the ``family`` module.
    awaiting_consent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # argon2id hash; None for accounts that only use Google sign-in.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    # Google's permanent account id, set at the first sign-in with Google (#82).
    google_sub: Mapped[str | None] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str | None] = mapped_column(String(32))
    locale: Mapped[str] = mapped_column(String(2), default="ar")
    role: Mapped[str] = mapped_column(String(16), default="student")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # TOTP MFA (#149): the secret is stored encrypted, never in plain text.
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    mfa_secret_encrypted: Mapped[str | None] = mapped_column(String(255))
    # Last TOTP time step accepted: the same code (or an older one) never works twice.
    mfa_last_step: Mapped[int | None] = mapped_column(BigInteger)
    # Set when the owner deleted the account (#159): the row stays, anonymised,
    # because purchase records the law makes us keep still point to it.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


ONE_TIME_PURPOSES = ("verify_email", "reset_password", "own_email", "new_email")


class OneTimeToken(IdMixin, TimestampMixin, TenantMixin, Base):
    """A single-use link: verify an email, reset a password, get a first or another email.

    Only the SHA-256 hash is stored; the plain token exists only in the email
    link. A token is valid if unused and not expired.
    """

    __tablename__ = "auth_one_time_tokens"
    __table_args__ = (one_of("purpose", ONE_TIME_PURPOSES, "purpose"),)

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    purpose: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # "own_email" and "new_email" only: the address the link went to, which the
    # account gets (#412, #435).
    email: Mapped[str | None] = mapped_column(CaseInsensitiveText)


class RefreshToken(IdMixin, TimestampMixin, TenantMixin, Base):
    """A rotating refresh token (stored hashed), part of one login "family".

    Every refresh replaces the token with a new one in the same family. If an
    already-replaced token is presented again, it was stolen and replayed: the
    whole family is revoked, logging out both the attacker and the user (#151).
    """

    __tablename__ = "auth_refresh_tokens"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # All tokens descending from one login share a family id (= session id).
    family_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Set when this token was exchanged for a new one (rotation).
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set when the family was revoked (logout, reuse detected, password reset).
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str | None] = mapped_column(String(300))
    ip_address: Mapped[str | None] = mapped_column(String(64))
    # Two-letter country from Cloudflare, for account-sharing alerts (#168).
    country: Mapped[str | None] = mapped_column(String(2))
    # Recognises the browser for this account only (#468, ``sign_ins.browser_hash``).
    browser_hash: Mapped[str | None] = mapped_column(String(64))
    # True when the login that started this family passed the second factor (#149).
    mfa: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class MfaRecoveryCode(IdMixin, TimestampMixin, TenantMixin, Base):
    """A one-time recovery code for when the authenticator phone is lost (#149).

    Ten are issued when MFA is turned on; only their SHA-256 hash is stored.
    """

    __tablename__ = "auth_mfa_recovery_codes"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
