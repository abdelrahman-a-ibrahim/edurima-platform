"""Admin pages about people (#422): find an account, see what it has, act on it.

``auth.people`` holds the rules about accounts. This router only puts together
what other modules know about the same person, and audits every change.
"""

from datetime import datetime
from typing import Annotated, Any, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, StringConstraints

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import ConflictError
from edurima.modules.admin import service
from edurima.modules.auth import people
from edurima.modules.auth.deps import Principal, require_role
from edurima.modules.billing import items
from edurima.modules.billing.service import order_number, orders_about
from edurima.modules.cohorts.service import taught_cohort_ids
from edurima.modules.learning.service import enrollments_of
from edurima.modules.notifications import sent
from edurima.modules.organisations.people import places_of
from edurima.modules.terms import service as terms
from edurima.modules.terms.service import Place

router = APIRouter(prefix="/admin/people", tags=["admin"])

AdminUser = Annotated[Principal, Depends(require_role("admin"))]
Role = Literal["student", "instructor", "admin"]
# How many orders and changes the page shows, newest first.
RECENT = 20


class AdminPersonOut(BaseModel):
    """One account in the list."""

    id: UUID
    full_name: str
    email: str | None
    username: str | None
    role: Role
    state: people.PersonState
    created_at: datetime
    last_login_at: datetime | None
    guardian_id: UUID | None
    guardian_name: str | None
    guardian_email: str | None


class NamedOut(BaseModel):
    """Something with a name and a page of its own."""

    id: UUID
    name: str


class PlaceOut(BaseModel):
    """A group or recorded course the person has, or had."""

    item_id: UUID
    kind: Literal["cohort", "course"]
    # The course of a group, to find other groups to move to (#434).
    course_id: UUID | None
    # An order paid for it: it ends with a refund, not by hand.
    ordered: bool
    # Empty when it no longer exists.
    course_title_en: str
    course_title_ar: str
    group_en: str
    group_ar: str
    status: str
    source: str
    since: datetime


class PersonOrderOut(BaseModel):
    """An order they paid, or that is for them."""

    id: UUID
    order_number: str
    status: str
    amount_minor: int
    refunded_minor: int
    currency: str
    created_at: datetime
    # A guardian paid it for this person.
    paid_by_other: bool


class PersonOrganisationOut(BaseModel):
    """An organisation they belong to."""

    id: UUID
    name: str
    role: str


class PersonChangeOut(BaseModel):
    """What an admin did to the account before."""

    created_at: datetime
    actor_email: str
    action: str
    before: dict[str, Any]
    after: dict[str, Any]


class PersonTermsOut(BaseModel):
    """A time they agreed to our legal texts (#486)."""

    created_at: datetime
    place: Place
    documents: list[str]
    text_version: str
    locale: str
    order_number: str | None


class PersonEmailOut(BaseModel):
    """An email they got, wait for, or didn't get (#488). Never what it said."""

    id: UUID
    kind: str
    state: sent.EmailState
    created_at: datetime
    at: datetime
    can_retry: bool


class AdminPersonDetailOut(AdminPersonOut):
    """One person's page."""

    phone: str | None
    locale: str
    school_account: bool
    two_step: bool
    google: bool
    devices: int
    children: list[NamedOut]
    places: list[PlaceOut]
    teaches: list[PlaceOut]
    orders: list[PersonOrderOut]
    organisations: list[PersonOrganisationOut]
    emails: list[PersonEmailOut]
    terms: list[PersonTermsOut]
    changes: list[PersonChangeOut]


class SuspendAccountIn(BaseModel):
    """Why the account stops; kept in the audit log."""

    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class RoleIn(BaseModel):
    """The new role. Admins are made by an operator only."""

    role: Literal["student", "instructor"]


@router.get("")
async def admin_people(
    admin: AdminUser,
    session: ReadSession,
    q: Annotated[str, Query(max_length=100)] = "",
    role: Role | None = None,
    before: Annotated[UUID | None, Query(description="Last id of the previous page")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[AdminPersonOut]:
    """Accounts by name, email or username, newest first."""
    found = await people.search(session, text=q.strip(), role=role, before_id=before, limit=limit)
    return [AdminPersonOut.model_validate(p, from_attributes=True) for p in found]


async def _place(
    session: ReadSession,
    item: items.Line,
    *,
    status: str,
    source: str,
    since: datetime,
    ordered: bool = False,
) -> PlaceOut:
    """A group or course with its names."""
    info = await items.describe(session, item)
    return PlaceOut(
        item_id=item.item_id,
        kind="course" if item.item_type == "course" else "cohort",
        course_id=next(iter(await items.course_ids(session, [item])), None),
        ordered=ordered,
        course_title_en=info.course_title_en if info else "",
        course_title_ar=info.course_title_ar if info else "",
        group_en=info.name_en if info else "",
        group_ar=info.name_ar if info else "",
        status=status,
        source=source,
        since=since,
    )


@router.get("/{user_id}")
async def admin_person(
    user_id: UUID, admin: AdminUser, session: ReadSession
) -> AdminPersonDetailOut:
    """Everything support needs about one person, on one page."""
    person = await people.get(session, user_id)
    places = [
        await _place(
            session,
            items.Line(row.item_type, row.item_id),
            status=row.status,
            source=row.source,
            since=row.since,
            ordered=row.ordered,
        )
        for row in await enrollments_of(session, user_id)
    ]
    # Only instructors have groups to teach.
    taught = await taught_cohort_ids(session, user_id) if person.role == "instructor" else []
    teaches = [
        await _place(
            session,
            items.Line("cohort", cohort_id),
            status="active",
            source="teaches",
            since=person.created_at,
        )
        for cohort_id in taught
    ]
    changes = await service.list_entries(
        session, limit=RECENT, target_type="user", target_id=user_id
    )
    return AdminPersonDetailOut(
        **{**vars(person), "children": [NamedOut(id=i, name=name) for i, name in person.children]},
        places=places,
        teaches=teaches,
        orders=[
            PersonOrderOut(
                id=o.id,
                order_number=order_number(o.id),
                status=o.status,
                amount_minor=o.amount_minor,
                refunded_minor=o.refunded_minor,
                currency=o.currency,
                created_at=o.created_at,
                paid_by_other=o.user_id != user_id,
            )
            for o in await orders_about(session, user_id, limit=RECENT)
        ],
        organisations=[
            PersonOrganisationOut(id=i, name=name, role=role)
            for i, name, role in await places_of(session, user_id)
        ],
        emails=[
            PersonEmailOut.model_validate(x, from_attributes=True)
            for x in await sent.list_to(session, person.email, limit=RECENT)
        ],
        terms=[
            PersonTermsOut(
                created_at=r.created_at,
                place=cast(Place, r.place),
                documents=r.documents,
                text_version=r.text_version,
                locale=r.locale,
                order_number=order_number(r.order_id) if r.order_id else None,
            )
            for r in await terms.list_for(session, user_id, limit=RECENT)
        ],
        changes=[PersonChangeOut.model_validate(c, from_attributes=True) for c in changes],
    )


async def _audit(
    session: WriteSession,
    request: Request,
    admin: Principal,
    user_id: UUID,
    action: str,
    before: dict[str, Any],
    after: dict[str, Any],
) -> None:
    """One entry about this account."""
    await service.record(
        session,
        request,
        admin,
        action=action,
        target_type="user",
        target_id=user_id,
        before=before,
        after=after,
    )


@router.post("/{user_id}/suspend", status_code=204)
async def admin_suspend(
    user_id: UUID, body: SuspendAccountIn, request: Request, admin: AdminUser, session: WriteSession
) -> None:
    """Stop an account and end its sessions. Nothing is deleted. Audited with the reason."""
    if await people.suspend(session, user_id):
        await _audit(
            session,
            request,
            admin,
            user_id,
            "user.suspend",
            {"suspended": False},
            {"suspended": True, "reason": body.reason},
        )


@router.post("/{user_id}/restore", status_code=204)
async def admin_restore(
    user_id: UUID, request: Request, admin: AdminUser, session: WriteSession
) -> None:
    """Let a suspended account in again. Audited."""
    if await people.restore(session, user_id):
        await _audit(
            session,
            request,
            admin,
            user_id,
            "user.restore",
            {"suspended": True},
            {"suspended": False},
        )


@router.post("/{user_id}/sign-out", status_code=204)
async def admin_sign_out(
    user_id: UUID, request: Request, admin: AdminUser, session: WriteSession
) -> None:
    """End every session of the account, e.g. after a lost phone. Audited."""
    devices = await people.sign_out(session, user_id)
    await _audit(
        session, request, admin, user_id, "user.sign_out", {"devices": devices}, {"devices": 0}
    )


@router.put("/{user_id}/role", status_code=204)
async def admin_change_role(
    user_id: UUID, body: RoleIn, request: Request, admin: AdminUser, session: WriteSession
) -> None:
    """Make an instructor, or a student again. Audited."""
    # Their groups need another instructor first.
    if body.role == "student" and await taught_cohort_ids(session, user_id):
        raise ConflictError("They still teach groups.", reason="teaches_groups")
    before = "student" if body.role == "instructor" else "instructor"
    if await people.change_role(session, user_id, body.role):
        await _audit(
            session, request, admin, user_id, "user.role", {"role": before}, {"role": body.role}
        )
