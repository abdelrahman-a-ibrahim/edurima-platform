"""Tenant (academy) model.

A tenant owns all business data (``tenant_id`` on every table). Until the LMS
product phase (#37) there is exactly one tenant: Edurima.
"""

from typing import Any

from sqlalchemy import String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from edurima.core.db.base import Base, IdMixin, TimestampMixin
from edurima.core.db.types import one_of


class Tenant(IdMixin, TimestampMixin, Base):
    """An academy using the platform."""

    __tablename__ = "tenants"
    __table_args__ = (
        one_of("default_locale", ("en", "ar"), "default_locale"),
        one_of("default_currency", ("EGP", "USD"), "default_currency"),
    )

    # Display name and URL-safe unique identifier, e.g. "edurima".
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(60), unique=True)
    # Main domain used to resolve the tenant from the request host (#37).
    primary_domain: Mapped[str | None] = mapped_column(String(253), unique=True)
    default_locale: Mapped[str] = mapped_column(String(2), default="ar")
    default_currency: Mapped[str] = mapped_column(String(3), default="EGP")
    # White-label settings (logo, colours, fonts), used from #40.
    branding: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
