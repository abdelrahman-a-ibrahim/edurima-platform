"""Organisations and agreements in the admin panel (#381). Every change is audited."""

from datetime import date, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.modules.admin.service import changed, snapshot
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import Principal, require_role
from edurima.modules.organisations import agreements as service
from edurima.modules.organisations.agreements import AGREEMENT_FIELDS, ORG_FIELDS
from edurima.modules.organisations.dates import state_of
from edurima.modules.organisations.models import Agreement, Organisation, OrgType
from edurima.modules.organisations.schemas import State

router = APIRouter(prefix="/admin", tags=["admin"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]
Name = Annotated[str, Field(min_length=1, max_length=160, pattern=r"\S")]


class OrganisationIn(BaseModel):
    """The whole form."""

    name: Name
    org_type: OrgType
    contact_name: str = Field(default="", max_length=120)
    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(default=None, max_length=32)
    notes: str = Field(default="", max_length=4000)
    archived: bool = False

    @field_validator("contact_email", "contact_phone", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        """An empty field in the form means "not given"."""
        return (value.strip() or None) if isinstance(value, str) else value


class AgreementIn(BaseModel):
    """The whole agreement form."""

    title: Name
    seats: int = Field(ge=1, le=100_000)
    # Teachers and managers together (#413).
    staff_places: int = Field(default=20, ge=1, le=10_000)
    starts_on: date
    ends_on: date
    notes: str = Field(default="", max_length=4000)
    course_ids: list[UUID] = Field(default=[], max_length=100)

    @model_validator(mode="after")
    def _in_order(self) -> "AgreementIn":
        """The last day can't come before the first."""
        if self.ends_on < self.starts_on:
            raise ValueError("The last day is before the first day.")
        return self


class AgreementOut(AgreementIn):
    """An agreement and what it is today."""

    id: UUID
    organisation_id: UUID
    state: State


class OrganisationOut(OrganisationIn):
    """An organisation, for the list."""

    id: UUID
    created_at: datetime
    # Agreements that give access today.
    running: int


class OrganisationDetailOut(OrganisationOut):
    """One organisation with all its agreements, latest first."""

    agreements: list[AgreementOut]


async def _agreements_out(session: AsyncSession, agreements: list[Agreement]) -> list[AgreementOut]:
    """Agreements with their courses."""
    courses = await service.course_ids_of(session, {a.id for a in agreements})
    return [
        AgreementOut(
            id=a.id,
            organisation_id=a.organisation_id,
            title=a.title,
            seats=a.seats,
            staff_places=a.staff_places,
            starts_on=a.starts_on,
            ends_on=a.ends_on,
            notes=a.notes,
            course_ids=courses[a.id],
            state=state_of(a),
        )
        for a in agreements
    ]


# The log is kept for good, so it says that the contact person changed, not who it is.
CONTACT = ("contact_name", "contact_email", "contact_phone")
LOGGED = tuple(f for f in ORG_FIELDS if f not in CONTACT)


def _fields(row: Organisation) -> dict[str, Any]:
    """The form's fields and what the list adds."""
    return {f: getattr(row, f) for f in (*ORG_FIELDS, "id", "created_at")}


async def _detail(session: AsyncSession, row: Organisation) -> OrganisationDetailOut:
    """One organisation with its agreements."""
    agreements = await _agreements_out(session, await service.list_agreements(session, {row.id}))
    return OrganisationDetailOut(
        **_fields(row),
        running=sum(a.state == "running" for a in agreements),
        agreements=agreements,
    )


# --- Organisations ---------------------------------------------------------------------------
@router.get("/organisations")
async def admin_organisations(
    _: AdminUser,
    session: ReadSession,
    archived: bool = False,
    before: Annotated[UUID | None, Query(description="Last id of the previous page")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[OrganisationOut]:
    """Organisations, newest first."""
    rows = await service.list_organisations(
        session, archived=archived, limit=limit, before_id=before
    )
    counts: dict[UUID, int] = {}
    for a in await service.list_agreements(session, {r.id for r in rows}):
        running = state_of(a) == "running"
        counts[a.organisation_id] = counts.get(a.organisation_id, 0) + running
    return [OrganisationOut(**_fields(r), running=counts.get(r.id, 0)) for r in rows]


@router.post("/organisations", status_code=status.HTTP_201_CREATED)
async def admin_add_organisation(
    body: OrganisationIn, user: AdminUser, request: Request, session: WriteSession
) -> OrganisationDetailOut:
    """Add an organisation; audited."""
    row = await service.save_organisation(session, body.model_dump())
    await audit(
        session,
        request,
        user,
        action="organisation.create",
        target_type="organisation",
        target_id=row.id,
        after=snapshot(row, LOGGED),
    )
    return await _detail(session, row)


@router.get("/organisations/{organisation_id}")
async def admin_organisation(
    organisation_id: UUID, _: AdminUser, session: ReadSession
) -> OrganisationDetailOut:
    """One organisation with its agreements."""
    return await _detail(session, await service.get_organisation(session, organisation_id))


@router.put("/organisations/{organisation_id}")
async def admin_save_organisation(
    organisation_id: UUID,
    body: OrganisationIn,
    user: AdminUser,
    request: Request,
    session: WriteSession,
) -> OrganisationDetailOut:
    """Change an organisation, or archive it; audited."""
    row = await service.get_organisation(session, organisation_id, lock=True)
    old, old_contact = snapshot(row, LOGGED), snapshot(row, CONTACT)
    await service.save_organisation(session, body.model_dump(), row)
    before, after = changed(old, snapshot(row, LOGGED))
    if snapshot(row, CONTACT) != old_contact:
        after["contact"] = "changed"
    if after:
        await audit(
            session,
            request,
            user,
            action="organisation.update",
            target_type="organisation",
            target_id=row.id,
            before=before,
            after=after,
        )
    return await _detail(session, row)


# --- Agreements ------------------------------------------------------------------------------
async def _agreement_snapshot(session: AsyncSession, agreement: Agreement) -> dict[str, Any]:
    """Fields and courses, for the audit log."""
    courses = (await service.course_ids_of(session, {agreement.id}))[agreement.id]
    return {
        **snapshot(agreement, AGREEMENT_FIELDS),
        "course_ids": sorted(str(c) for c in courses),
    }


@router.post("/organisations/{organisation_id}/agreements", status_code=status.HTTP_201_CREATED)
async def admin_add_agreement(
    organisation_id: UUID,
    body: AgreementIn,
    user: AdminUser,
    request: Request,
    session: WriteSession,
) -> AgreementOut:
    """Write a draft agreement; it gives no access yet. Audited."""
    organisation = await service.get_organisation(session, organisation_id)
    values = body.model_dump()
    row = await service.save_agreement(session, organisation.id, values, values.pop("course_ids"))
    await audit(
        session,
        request,
        user,
        action="agreement.create",
        target_type="agreement",
        target_id=row.id,
        after={"organisation": organisation.name, **await _agreement_snapshot(session, row)},
    )
    return (await _agreements_out(session, [row]))[0]


@router.put("/agreements/{agreement_id}")
async def admin_save_agreement(
    agreement_id: UUID,
    body: AgreementIn,
    user: AdminUser,
    request: Request,
    session: WriteSession,
) -> AgreementOut:
    """Change seats, dates or courses, also while it runs; audited."""
    row = await service.get_agreement(session, agreement_id)
    old = await _agreement_snapshot(session, row)
    values = body.model_dump()
    await service.save_agreement(
        session, row.organisation_id, values, values.pop("course_ids"), row
    )
    before, after = changed(old, await _agreement_snapshot(session, row))
    if after:
        await audit(
            session,
            request,
            user,
            action="agreement.update",
            target_type="agreement",
            target_id=row.id,
            before=before,
            after=after,
        )
    return (await _agreements_out(session, [row]))[0]


async def _move(
    session: AsyncSession, request: Request, user: Principal, row: Agreement, action: str
) -> AgreementOut:
    """Activate or end, with the audit entry."""
    old = row.status
    await (service.activate if action == "activate" else service.end)(session, row)
    await audit(
        session,
        request,
        user,
        action=f"agreement.{action}",
        target_type="agreement",
        target_id=row.id,
        before={"status": old},
        after={"status": row.status, "title": row.title},
    )
    return (await _agreements_out(session, [row]))[0]


@router.post("/agreements/{agreement_id}/activate")
async def admin_activate_agreement(
    agreement_id: UUID, user: AdminUser, request: Request, session: WriteSession
) -> AgreementOut:
    """Both sides agreed: access opens on the first day. Audited."""
    row = await service.get_agreement(session, agreement_id)
    return await _move(session, request, user, row, "activate")


@router.post("/agreements/{agreement_id}/end")
async def admin_end_agreement(
    agreement_id: UUID, user: AdminUser, request: Request, session: WriteSession
) -> AgreementOut:
    """Stop an agreement now; access closes at once. Audited."""
    row = await service.get_agreement(session, agreement_id)
    return await _move(session, request, user, row, "end")
