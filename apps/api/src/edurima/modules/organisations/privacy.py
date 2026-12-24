"""Personal data held by ``organisations`` (#382): memberships and invitations."""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.privacy import personal_data_eraser, personal_data_exporter, rows_to_json
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.managed import get_accounts
from edurima.modules.organisations.models import (
    ClassMember,
    Organisation,
    OrganisationClass,
    OrganisationInvitation,
    OrganisationMember,
)


async def _email(session: AsyncSession, user_id: UUID) -> str | None:
    """The account's own address, which invitations are found by."""
    account = (await get_accounts(session, {user_id})).get(user_id)
    return account.email if account else None


@personal_data_exporter("organisations")
async def export_organisations(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """The schools and companies the person belongs to, with their classes."""
    rows = await session.execute(
        select(OrganisationMember, Organisation.name)
        .join(Organisation, Organisation.id == OrganisationMember.organisation_id)
        .where(
            OrganisationMember.tenant_id == current_tenant(), OrganisationMember.user_id == user_id
        )
        .order_by(OrganisationMember.id)
    )
    result = []
    for member, name in rows.all():
        classes = await session.scalars(
            select(OrganisationClass.name)
            .join(ClassMember, ClassMember.class_id == OrganisationClass.id)
            .where(ClassMember.member_id == member.id)
            .order_by(OrganisationClass.id)
        )
        fields = rows_to_json([member], ("role", "created_at", "consent_version"))[0]
        result.append({"organisation": name, **fields, "classes": list(classes)})
    return result


@personal_data_exporter("organisation_invitations")
async def export_invitations(session: AsyncSession, user_id: UUID) -> list[dict[str, Any]]:
    """Invitations sent to the person's email that wait for an answer."""
    email = await _email(session, user_id)
    if not email:
        return []
    rows = await session.scalars(
        select(OrganisationInvitation)
        .where(
            OrganisationInvitation.tenant_id == current_tenant(),
            OrganisationInvitation.email == email,
        )
        .order_by(OrganisationInvitation.id)
    )
    return rows_to_json(list(rows), ("created_at", "email", "full_name", "role", "expires_at"))


@personal_data_eraser("organisations")
async def erase_organisations(session: AsyncSession, user_id: UUID) -> None:
    """Leave every organisation, and drop invitations to the person's email."""
    tenant = current_tenant()
    await session.execute(
        delete(OrganisationMember).where(
            OrganisationMember.tenant_id == tenant, OrganisationMember.user_id == user_id
        )
    )
    if email := await _email(session, user_id):
        await session.execute(
            delete(OrganisationInvitation).where(
                OrganisationInvitation.tenant_id == tenant, OrganisationInvitation.email == email
            )
        )
