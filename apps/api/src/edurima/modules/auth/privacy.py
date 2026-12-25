"""Personal data held by ``auth`` (#159): the profile and sign-in history.

Exported here; erasing the account itself is ``service.delete_account``,
which runs last, after every other module's eraser.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import as_json, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.models import OneTimeToken, RefreshToken, User

PROFILE_FIELDS = (
    "id",
    "email",
    "username",
    "full_name",
    "phone",
    "locale",
    "role",
    "created_at",
    "email_verified_at",
    "last_login_at",
    "mfa_enabled",
    "google_sub",
)
# Addresses the person asked to use (#412, #435); the link itself is a secret.
NEW_EMAIL_FIELDS = ("created_at", "email", "expires_at", "used_at")
SIGN_IN_FIELDS = ("created_at", "expires_at", "revoked_at", "user_agent", "ip_address", "country")


@personal_data_exporter("account")
async def export_account(session: AsyncSession, user_id: UUID) -> dict[str, Any]:
    """The profile (never the password hash or MFA secret)."""
    user = await session.get(User, user_id)
    if user is None or user.tenant_id != current_tenant():
        return {}
    return {field: as_json(getattr(user, field)) for field in PROFILE_FIELDS}


@personal_data_exporter("sign_ins")
async def export_sign_ins(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Every stored sign-in token record: when, from which browser, IP and country."""
    rows = await session.scalars(
        select(RefreshToken)
        .where(RefreshToken.tenant_id == current_tenant(), RefreshToken.user_id == user_id)
        .order_by(RefreshToken.created_at)
    )
    return rows_to_json(list(rows), SIGN_IN_FIELDS)


@personal_data_exporter("new_emails")
async def export_new_emails(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Other addresses the person asked to use; kept a week after the link expires."""
    rows = await session.scalars(
        select(OneTimeToken)
        .where(
            OneTimeToken.tenant_id == current_tenant(),
            OneTimeToken.user_id == user_id,
            OneTimeToken.email.is_not(None),
        )
        .order_by(OneTimeToken.created_at)
    )
    return rows_to_json(list(rows), NEW_EMAIL_FIELDS)
