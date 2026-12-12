"""User accounts.

A user belongs to one tenant; the same email can exist in two different
academies. Emails are case-insensitive. Passwords are stored only as argon2id
hashes (``password_hash`` is empty for Google-only accounts).
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TenantMixin, TimestampMixin
from edurima.core.db.types import CaseInsensitiveText, one_of

ROLES = ("student", "instructor", "admin")


class User(IdMixin, TimestampMixin, TenantMixin, Base):
    """A person who can log in: student, instructor or admin."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("tenant_id", "email"),
        one_of("role", ROLES, "role"),
        one_of("locale", ("en", "ar"), "locale"),
    )

    email: Mapped[str] = mapped_column(CaseInsensitiveText)
    # argon2id hash; None for accounts that only use Google sign-in.
    password_hash: Mapped[str | None] = mapped_column(String(255))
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
