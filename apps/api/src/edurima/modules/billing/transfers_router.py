"""Admin panel, Settings: where students send InstaPay transfers (#484)."""

from dataclasses import asdict
from typing import Annotated, Self

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, StringConstraints, model_validator

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import changed
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import AppSettings, Principal, enforce_rate_limit, require_role
from edurima.modules.auth.service import get_user_contact
from edurima.modules.billing import transfers

router = APIRouter(prefix="/admin/transfer-settings", tags=["admin"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]


class TransferSettingsIn(BaseModel):
    """The address, the name behind it, and the times."""

    # An InstaPay address: a name, "@", and the bank or "instapay".
    address: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            to_lower=True,
            max_length=100,
            pattern=r"^\s*[A-Za-z0-9][A-Za-z0-9._-]*@[A-Za-z0-9]{2,30}\s*$",
        ),
    ]
    holder: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    hold_hours: Annotated[int, Field(ge=2, le=168)]
    reminder_hours: Annotated[int, Field(ge=0, le=84)]

    @model_validator(mode="after")
    def _reminder_in_time(self) -> Self:
        """A reminder in the first half of the hold would follow the first email at once."""
        if 2 * self.reminder_hours > self.hold_hours:
            raise ValueError("The reminder must come in the second half of the hold.")
        return self


class TransferSettingsOut(BaseModel):
    """What counts now; ``address`` is null while nobody set it."""

    address: str | None
    holder: str | None
    hold_hours: int
    reminder_hours: int
    # Whether a student can pay by InstaPay now. Outside production an example
    # address stands in until one is set.
    open: bool


@router.get("")
async def read_transfer_settings(
    _: AdminUser, session: ReadSession, settings: AppSettings
) -> TransferSettingsOut:
    """How students pay by InstaPay now."""
    saved = await transfers.saved_rules(session) or transfers.TransferRules()
    now = await transfers.get_rules(session, settings)
    return TransferSettingsOut(**asdict(saved), open=now.address is not None)


@router.put("")
async def save_transfer_settings(
    body: TransferSettingsIn, admin: AdminUser, request: Request, session: WriteSession
) -> TransferSettingsOut:
    """Set or change it. Audited; every admin gets an email about another address or name."""
    await enforce_rate_limit(
        request, f"transfer-settings:user:{admin.user_id}", limit=10, window_seconds=3600
    )
    old = await transfers.saved_rules(session)
    new = transfers.TransferRules(**body.model_dump())
    contact = await get_user_contact(session, admin.user_id)
    row = await transfers.save_rules(session, new, changed_by=contact.full_name if contact else "")
    before, after = changed(asdict(old) if old else {}, asdict(new))
    if after:
        await audit(
            session,
            request,
            admin,
            action="transfer_settings.set",
            target_type="transfer_settings",
            target_id=row.id,
            before=before,
            after=after,
        )
    return TransferSettingsOut(**asdict(new), open=True)
