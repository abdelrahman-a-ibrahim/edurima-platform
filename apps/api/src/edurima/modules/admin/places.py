"""Places an admin gives, moves or ends by hand (#434).

Everything about one change is one transaction: the seat, the enrollment, the
email and the audit entry. What an order paid for ends only with a refund.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, StringConstraints, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings, get_settings
from edurima.core.db.deps import WriteSession
from edurima.core.errors import BadRequestError, ConflictError
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.admin import service
from edurima.modules.auth import people
from edurima.modules.auth.deps import AppSettings, Principal, require_role
from edurima.modules.auth.service import get_readers
from edurima.modules.billing import items
from edurima.modules.cohorts.service import (
    get_schedule,
    move_seat,
    release_seat,
    reserve_seat,
)
from edurima.modules.family.places import student_for
from edurima.modules.learning.lessons import get_course_on_sale
from edurima.modules.learning.service import (
    end_free_place,
    grant_cohort_access,
    grant_course_access,
    move_enrollment,
    owns_cohort,
    owns_course,
)

router = APIRouter(prefix="/admin/people/{user_id}/places", tags=["admin"])

AdminUser = Annotated[Principal, Depends(require_role("admin"))]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class PlaceIn(BaseModel):
    """A group or a recorded course (exactly one), and why; the reason is audited."""

    cohort_id: UUID | None = None
    course_id: UUID | None = None
    reason: Reason

    @model_validator(mode="after")
    def _one_of_them(self) -> "PlaceIn":
        """Refuse none and both."""
        if (self.cohort_id is None) == (self.course_id is None):
            raise ValueError("Give a group or a recorded course.")
        return self

    @property
    def line(self) -> items.Line:
        """The same as an order would name it."""
        if self.cohort_id is not None:
            return items.Line("cohort", self.cohort_id)
        assert self.course_id is not None  # noqa: S101 (checked above)
        return items.Line("course", self.course_id)


class PlaceMoveIn(BaseModel):
    """From one group to another of the same course."""

    from_cohort_id: UUID
    to_cohort_id: UUID
    reason: Reason


async def _describe(session: AsyncSession, line: items.Line) -> items.ItemInfo:
    """The group or course with its names.

    Raises:
        BadRequestError: It doesn't exist.
    """
    info = await items.describe(session, line)
    if info is None:
        raise BadRequestError("Unknown group or course.", reason="unknown_place")
    return info


async def _check_may_study(
    session: AsyncSession, settings: Settings, person: people.PersonDetail, line: items.Line
) -> None:
    """The rules of a sale, without the money: age, the guardian's agreement, own account.

    Raises:
        NotEligibleError: See ``family.places``.
        ConflictError: An admin's or a stopped account.
    """
    if person.role == "admin" or person.state == "suspended":
        raise ConflictError("This account can't take a course.", reason="cannot_study")
    [(course_id, starts_on)] = (await items.starts_on(session, [line])).items()
    await student_for(
        session,
        settings,
        # A child's place is always asked for by the guardian.
        caller_id=person.guardian_id or person.id,
        student_id=person.id if person.guardian_id else None,
        course_id=course_id,
        starts_on=starts_on,
        paying=False,
    )


async def _email(session: AsyncSession, user_id: UUID, line: items.Line, *, kind: str) -> None:
    """Tell the student, or the guardian of a child, with the times of the lectures."""
    reader = (await get_readers(session, {user_id})).get(user_id)
    if reader is None:
        return
    info, arabic = await _describe(session, line), reader.locale == "ar"
    lectures = await get_schedule(session, line.item_id) if line.item_type == "cohort" else []
    await enqueue_job(
        session,
        "notifications.send_place",
        {
            "kind": kind,
            "user_id": str(user_id),
            "email": reader.email,
            "name": reader.name,
            "locale": reader.locale,
            "student": reader.student,
            "item_type": line.item_type,
            "course_title": info.course_title_ar if arabic else info.course_title_en,
            "cohort_name": info.name_ar if arabic else info.name_en,
            "cohort_starts_on": info.starts_on.isoformat() if info.starts_on else "",
            "timezone": info.timezone,
            "schedule": [
                {
                    "title_en": x.title_en,
                    "title_ar": x.title_ar,
                    "starts_at": x.starts_at.isoformat(),
                }
                for x in lectures
                # What is over is no news.
                if x.status == "scheduled"
            ],
            "link": f"{get_settings().web_base_url}/{reader.locale}/dashboard",
        },
        tenant_id=current_tenant(),
    )


async def _audit(
    session: AsyncSession,
    request: Request,
    admin: Principal,
    user_id: UUID,
    action: str,
    after: dict[str, Any],
    before: dict[str, Any] | None = None,
) -> None:
    """One entry on the person's page."""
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


def _names(info: items.ItemInfo) -> dict[str, str]:
    """A place in the audit log."""
    return {"course": info.course_title_en, **({"group": info.name_en} if info.name_en else {})}


@router.post("", status_code=204)
async def admin_give_place(
    user_id: UUID,
    body: PlaceIn,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
    settings: AppSettings,
) -> None:
    """A free place in a group with a free seat, or in a recorded course."""
    person, line = await people.get(session, user_id), body.line
    info = await _describe(session, line)
    await _check_may_study(session, settings, person, line)
    if line.item_type == "cohort":
        if await owns_cohort(session, user_id, line.item_id):
            raise ConflictError("They already have it.", reason="has_place")
        await reserve_seat(session, line.item_id, user_id=user_id, by_admin=True)
        await grant_cohort_access(
            session, user_id=user_id, cohort_id=line.item_id, source="free", order_id=None
        )
    else:
        if await owns_course(session, user_id, line.item_id):
            raise ConflictError("They already have it.", reason="has_place")
        # Published, with at least one lesson: the same as in the shop.
        await get_course_on_sale(session, line.item_id)
        await grant_course_access(
            session, user_id=user_id, course_id=line.item_id, source="free", order_id=None
        )
    await _email(session, user_id, line, kind="given")
    after = {**_names(info), "reason": body.reason}
    await _audit(session, request, admin, user_id, "place.give", after)


@router.post("/move", status_code=204)
async def admin_move_place(
    user_id: UUID,
    body: PlaceMoveIn,
    admin: AdminUser,
    request: Request,
    session: WriteSession,
    settings: AppSettings,
) -> None:
    """To another group of the same course; the order, if any, goes along."""
    person = await people.get(session, user_id)
    old, new = (items.Line("cohort", x) for x in (body.from_cohort_id, body.to_cohort_id))
    before, info = await _describe(session, old), await _describe(session, new)
    courses = [await items.course_ids(session, [line]) for line in (old, new)]
    if old == new or courses[0] != courses[1]:
        raise BadRequestError("Choose another group of the same course.", reason="other_course")
    await _check_may_study(session, settings, person, new)
    if await owns_cohort(session, user_id, new.item_id):
        raise ConflictError("They already have it.", reason="has_place")
    await move_seat(session, from_cohort_id=old.item_id, to_cohort_id=new.item_id, user_id=user_id)
    await move_enrollment(
        session, user_id=user_id, from_cohort_id=old.item_id, to_cohort_id=new.item_id
    )
    await _email(session, user_id, new, kind="moved")
    after = {**_names(info), "reason": body.reason}
    await _audit(session, request, admin, user_id, "place.move", after, _names(before))


@router.post("/end", status_code=204)
async def admin_end_place(
    user_id: UUID, body: PlaceIn, admin: AdminUser, request: Request, session: WriteSession
) -> None:
    """Close a place nobody paid for, and free its seat. A paid one ends with a refund."""
    line = body.line
    info = await _describe(session, line)
    if not await end_free_place(session, user_id=user_id, item_id=line.item_id):
        raise ConflictError("An order paid for this place.", reason="place_paid")
    if line.item_type == "cohort":
        await release_seat(session, line.item_id)
    after = {**_names(info), "reason": body.reason}
    await _audit(session, request, admin, user_id, "place.end", after)
