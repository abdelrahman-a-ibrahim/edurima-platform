"""Points and the weekly board for students, their guardians and the admin (#377)."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import NotFoundError
from edurima.modules.admin.service import record as audit
from edurima.modules.auth import managed
from edurima.modules.auth.deps import CurrentUser, Principal, require_role
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.points import service
from edurima.modules.points.nicknames import shown

router = APIRouter(tags=["points"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]
Worth = Annotated[int, Field(ge=0, le=100)]
Group = Literal["9-11", "12-14", "15-17"]
GROUPS: dict[str, tuple[int, int]] = {f"{a}-{b}": (a, b) for a, b in service.AGE_GROUPS}


class PointValues(BaseModel):
    """What each thing is worth, and the switch for all of it."""

    enabled: bool
    lecture: Worth
    lesson: Worth
    exercise: Worth


class MyPointsOut(BaseModel):
    """A student's points and how they appear on the board."""

    group: Group
    this_week: int
    total: int
    # Null before the first points.
    nickname_en: str | None
    nickname_ar: str | None
    on_board: bool
    # The guardian took the student off the board; only they can undo it.
    guardian_allows: bool
    values: PointValues


class BoardRowOut(BaseModel):
    """One place. Never a real name, and never an id."""

    place: int
    nickname_en: str
    nickname_ar: str
    points: int
    me: bool


class BoardOut(BaseModel):
    """One week of one age group: the first places, then the student if further down."""

    group: Group
    starts_at: datetime
    # The last moment that counts is just before this.
    ends_at: datetime
    rows: list[BoardRowOut]


class MyChoiceIn(BaseModel):
    """Join or leave the board, or ask for another nickname."""

    on_board: bool | None = None
    new_nickname: bool = False


class GuardianChoiceIn(BaseModel):
    """Whether the child may be on the board."""

    allowed: bool


class AdminBoardRowOut(BaseModel):
    """A place with the student behind the nickname, for admins only."""

    place: int
    nickname_en: str
    nickname_ar: str
    points: int
    user_id: UUID
    name: str


async def _require_enabled(session: AsyncSession) -> service.Values:
    """While points are off, nothing here exists for students and guardians."""
    values = await service.get_values(session)
    if not values.enabled:
        raise NotFoundError("Points are off.")
    return values


async def _points(session: AsyncSession, user_id: UUID) -> MyPointsOut:
    """A student's own summary; 404 for adults."""
    values = await _require_enabled(session)
    group = await service.student_group(session, user_id)
    this_week, total = await service.totals_of(session, user_id)
    profile = await service.get_profile(session, user_id)
    names = shown(profile.nick_word, profile.nick_number) if profile else (None, None)
    return MyPointsOut(
        group=f"{group[0]}-{group[1]}",  # type: ignore[arg-type]
        this_week=this_week,
        total=total,
        nickname_en=names[0],
        nickname_ar=names[1],
        on_board=profile.on_board if profile else True,
        guardian_allows=profile.guardian_allows if profile else True,
        values=PointValues(**vars(values)),
    )


# --- The student -----------------------------------------------------------------------------
@router.get("/me/points")
async def my_points(user: CurrentUser, session: ReadSession) -> MyPointsOut:
    """The caller's points. 404 for adults and while points are off."""
    return await _points(session, user.user_id)


@router.put("/me/points")
async def change_my_points(
    body: MyChoiceIn, user: CurrentUser, session: WriteSession
) -> MyPointsOut:
    """Leave or join the board, or take another nickname."""
    await service.student_group(session, user.user_id)
    if body.on_board is not None:
        await service.set_choice(session, user.user_id, on_board=body.on_board)
    if body.new_nickname:
        await service.change_nickname(session, user.user_id)
    return await _points(session, user.user_id)


@router.get("/me/board")
async def my_board(
    user: CurrentUser, session: ReadSession, week: Literal["this", "last"] = "this"
) -> BoardOut:
    """The board of the caller's own age group; there is no way to ask for another."""
    await _require_enabled(session)
    group = await service.student_group(session, user.user_id)
    back = 1 if week == "last" else 0
    start = service.week_start(back=back)
    rows = await service.board(session, group, weeks_back=back, also=user.user_id)
    out = []
    for row in rows:
        en, ar = shown(row.nick_word, row.nick_number)
        out.append(
            BoardRowOut(
                place=row.place,
                nickname_en=en,
                nickname_ar=ar,
                points=row.points,
                me=row.user_id == user.user_id,
            )
        )
    return BoardOut(
        group=f"{group[0]}-{group[1]}",  # type: ignore[arg-type]
        starts_at=start,
        ends_at=service.week_start(back=back - 1),
        rows=out,
    )


# --- The guardian ----------------------------------------------------------------------------
@router.get("/family/children/{child_id}/points")
async def child_points(child_id: UUID, user: CurrentUser, session: ReadSession) -> MyPointsOut:
    """A child's points, for their guardian."""
    child = await managed.get_child(session, user.user_id, child_id, lock=False)
    return await _points(session, child.id)


@router.put("/family/children/{child_id}/points")
async def change_child_points(
    child_id: UUID, body: GuardianChoiceIn, user: CurrentUser, session: WriteSession
) -> MyPointsOut:
    """Take a child off the board, or let them back on it."""
    child = await managed.get_child(session, user.user_id, child_id)
    await service.set_choice(session, child.id, guardian_allows=body.allowed)
    return await _points(session, child.id)


# --- Admin -----------------------------------------------------------------------------------
@router.get("/admin/points/settings", tags=["admin"])
async def admin_point_settings(_: AdminUser, session: ReadSession) -> PointValues:
    """The values in force."""
    return PointValues(**vars(await service.get_values(session)))


@router.put("/admin/points/settings", tags=["admin"])
async def admin_save_point_settings(
    body: PointValues, admin: AdminUser, request: Request, session: WriteSession
) -> PointValues:
    """Change the values from now on; points already earned stay. Audited."""
    before = vars(await service.get_values(session))
    row_id = await service.set_values(session, service.Values(**body.model_dump()))
    await audit(
        session,
        request,
        admin,
        action="points.update",
        target_type="points",
        target_id=row_id,
        before=before,
        after=body.model_dump(),
    )
    return body


@router.get("/admin/points/board", tags=["admin"])
async def admin_board(
    _: AdminUser,
    session: ReadSession,
    group: Group,
    week: Literal["this", "last"] = "this",
    size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[AdminBoardRowOut]:
    """One group's board with the names behind the nicknames."""
    back = 1 if week == "last" else 0
    rows = await service.board(session, GROUPS[group], weeks_back=back, size=size)
    contacts = await get_user_contacts(session, {r.user_id for r in rows})
    out = []
    for row in rows:
        en, ar = shown(row.nick_word, row.nick_number)
        contact = contacts.get(row.user_id)
        out.append(
            AdminBoardRowOut(
                place=row.place,
                nickname_en=en,
                nickname_ar=ar,
                points=row.points,
                user_id=row.user_id,
                name=contact.full_name if contact else "",
            )
        )
    return out
