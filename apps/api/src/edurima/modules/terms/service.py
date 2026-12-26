"""Agreeing to the legal texts: the version in force, and the records (#486).

Public interface for other modules: ``TermsIn`` (what a form sends),
``check_version``, ``record`` and ``list_for``.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import ConflictError
from edurima.core.tenancy import current_tenant
from edurima.modules.terms.models import TermsRecord

# The date of the legal texts in force. It is LEGAL_UPDATED in the web app's
# ``content/legal/types.ts``: change both together (a test compares them).
TERMS_VERSION = "2026-12-26"

Place = Literal["signup", "google", "instructor", "checkout"]

# Which texts each place names next to its box or button.
DOCUMENTS: dict[Place, tuple[str, ...]] = {
    "signup": ("terms", "privacy"),
    "google": ("terms", "privacy"),
    "instructor": ("terms", "privacy"),
    "checkout": ("terms", "refunds"),
}


class TermsIn(BaseModel):
    """The person ticked "I agree": which texts they were shown, in which language."""

    version: str = Field(min_length=1, max_length=20)
    locale: Literal["en", "ar"]


def check_version(terms: TermsIn) -> None:
    """The page must have shown the texts in force.

    Raises:
        ConflictError: It was opened before the texts changed (``terms_changed``).
    """
    if terms.version != TERMS_VERSION:
        raise ConflictError("The terms changed.", reason="terms_changed")


async def record(
    session: AsyncSession,
    *,
    user_id: UUID,
    place: Place,
    locale: str,
    ip: str | None,
    order_id: UUID | None = None,
) -> None:
    """Remember that this person agreed to the texts in force, in the caller's transaction.

    An order keeps its first record: a repeated request changes nothing.
    """
    if order_id is not None and await session.scalar(
        select(TermsRecord.id).where(
            TermsRecord.tenant_id == current_tenant(), TermsRecord.order_id == order_id
        )
    ):
        return
    session.add(
        TermsRecord(
            tenant_id=current_tenant(),
            user_id=user_id,
            place=place,
            documents=list(DOCUMENTS[place]),
            text_version=TERMS_VERSION,
            locale=locale,
            ip_address=ip,
            order_id=order_id,
        )
    )
    await session.flush()


async def list_for(
    session: AsyncSession, user_id: UUID, *, limit: int | None = None
) -> list[TermsRecord]:
    """What this person agreed to, newest first."""
    rows = await session.scalars(
        select(TermsRecord)
        .where(TermsRecord.tenant_id == current_tenant(), TermsRecord.user_id == user_id)
        .order_by(TermsRecord.id.desc())
        .limit(limit)
    )
    return list(rows)
