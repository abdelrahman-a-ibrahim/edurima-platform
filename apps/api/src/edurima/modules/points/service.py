"""Points: earning them, the weekly board, and leaving it (#377).

Other modules call ``award`` when a student finishes something. It does nothing
for adults, for a thing that was counted before, and while points are off.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import NotFoundError
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.managed import active_ids
from edurima.modules.family.service import CAIRO, aged, ages_of
from edurima.modules.points.models import PointEntry, PointProfile, PointSettings
from edurima.modules.points.nicknames import new_nickname

# The same groups as the website (config/nextgen.ts): a board never mixes them.
AGE_GROUPS = ((9, 11), (12, 14), (15, 17))
BOARD_SIZE = 10


@dataclass(frozen=True)
class Values:
    """The point values in force."""

    enabled: bool = True
    lecture: int = 10
    lesson: int = 5
    exercise: int = 10


@dataclass(frozen=True)
class BoardRow:
    """One place on the board. Students with the same points share a place."""

    user_id: UUID
    place: int
    points: int
    nick_word: str
    nick_number: int


def group_of(age: int) -> tuple[int, int] | None:
    """The age group, or None outside 9 to 17."""
    return next((g for g in AGE_GROUPS if g[0] <= age <= g[1]), None)


def week_start(now: datetime | None = None, *, back: int = 0) -> datetime:
    """Saturday 00:00 in Cairo of this week, or of ``back`` weeks before."""
    local = (now or datetime.now(CAIRO)).astimezone(CAIRO)
    # Monday is 0, so Saturday (5) needs 0 days back and Friday 6.
    day = local.date() - timedelta(days=(local.weekday() + 2) % 7 + 7 * back)
    return datetime(day.year, day.month, day.day, tzinfo=CAIRO)


# --- Settings --------------------------------------------------------------------------------
async def get_values(session: AsyncSession) -> Values:
    """What each thing is worth now."""
    row = await session.scalar(
        select(PointSettings).where(PointSettings.tenant_id == current_tenant())
    )
    return Values(row.enabled, row.lecture, row.lesson, row.exercise) if row else Values()


async def set_values(session: AsyncSession, values: Values) -> UUID:
    """Change them for what is earned from now on; returns the row's id."""
    fields = {
        "enabled": values.enabled,
        "lecture": values.lecture,
        "lesson": values.lesson,
        "exercise": values.exercise,
    }
    row_id: UUID | None = await session.scalar(
        insert(PointSettings)
        .values(tenant_id=current_tenant(), **fields)
        .on_conflict_do_update(
            index_elements=["tenant_id"], set_={**fields, "updated_at": func.now()}
        )
        .returning(PointSettings.id)
    )
    assert row_id is not None  # noqa: S101 (an upsert always returns its row)
    return row_id


# --- Earning ---------------------------------------------------------------------------------
async def award(
    session: AsyncSession, user_id: UUID, kind: str, source_id: UUID, *, share: float = 1
) -> int:
    """Give the points for one thing, once; returns how many were added.

    ``share`` is the part that was done well, for an exercise with some wrong answers.
    """
    age = (await ages_of(session, {user_id})).get(user_id)
    if age is None or group_of(age) is None:
        return 0
    values = await get_values(session)
    worth = {"lecture": values.lecture, "lesson": values.lesson, "exercise": values.exercise}
    points = round(worth[kind] * share)
    if not values.enabled or points < 1:
        return 0
    added = await session.scalar(
        insert(PointEntry)
        .values(
            tenant_id=current_tenant(),
            user_id=user_id,
            kind=kind,
            source_id=source_id,
            points=points,
        )
        .on_conflict_do_nothing(index_elements=["user_id", "kind", "source_id"])
        .returning(PointEntry.points)
    )
    if added:
        await get_or_make_profile(session, user_id)
    return added or 0


# --- The student's place ---------------------------------------------------------------------
async def get_profile(session: AsyncSession, user_id: UUID) -> PointProfile | None:
    """The student's nickname and choices; None before the first points."""
    return await session.scalar(
        select(PointProfile).where(
            PointProfile.tenant_id == current_tenant(), PointProfile.user_id == user_id
        )
    )


async def get_or_make_profile(session: AsyncSession, user_id: UUID) -> PointProfile:
    """The profile, made with a random nickname the first time."""
    while (profile := await get_profile(session, user_id)) is None:
        word, number = new_nickname()
        # Taken nickname, or another request was first: look again.
        await session.execute(
            insert(PointProfile)
            .values(
                tenant_id=current_tenant(),
                user_id=user_id,
                nick_word=word,
                nick_number=number,
                on_board=True,
                guardian_allows=True,
            )
            .on_conflict_do_nothing()
        )
    return profile


async def change_nickname(session: AsyncSession, user_id: UUID) -> PointProfile:
    """Another random nickname."""
    profile = await get_or_make_profile(session, user_id)
    while True:
        word, number = new_nickname()
        taken = await session.scalar(
            select(PointProfile.id).where(
                PointProfile.tenant_id == current_tenant(),
                PointProfile.nick_word == word,
                PointProfile.nick_number == number,
            )
        )
        if taken is None:
            break
    profile.nick_word, profile.nick_number = word, number
    await session.flush()
    return profile


async def set_choice(
    session: AsyncSession,
    user_id: UUID,
    *,
    on_board: bool | None = None,
    guardian_allows: bool | None = None,
) -> PointProfile:
    """Join or leave the board: the student's choice, or the guardian's."""
    profile = await get_or_make_profile(session, user_id)
    if on_board is not None:
        profile.on_board = on_board
    if guardian_allows is not None:
        profile.guardian_allows = guardian_allows
    await session.flush()
    return profile


async def student_group(session: AsyncSession, user_id: UUID) -> tuple[int, int]:
    """The student's age group.

    Raises:
        NotFoundError: Not a student aged 9 to 17: points aren't for them.
    """
    age = (await ages_of(session, {user_id})).get(user_id)
    group = group_of(age) if age is not None else None
    if group is None:
        raise NotFoundError("Points are for students aged 9 to 17.")
    return group


async def totals_of(
    session: AsyncSession, user_id: UUID, *, weeks_back: int = 0
) -> tuple[int, int]:
    """The student's points this week (or ``weeks_back`` weeks ago), and altogether."""
    this_week = func.coalesce(
        func.sum(PointEntry.points).filter(
            PointEntry.earned_at >= week_start(back=weeks_back),
            PointEntry.earned_at < week_start(back=weeks_back - 1),
        ),
        0,
    )
    row = (
        await session.execute(
            select(this_week, func.coalesce(func.sum(PointEntry.points), 0)).where(
                PointEntry.tenant_id == current_tenant(), PointEntry.user_id == user_id
            )
        )
    ).one()
    return int(row[0]), int(row[1])


# --- The board -------------------------------------------------------------------------------
async def board(
    session: AsyncSession,
    group: tuple[int, int],
    *,
    weeks_back: int = 0,
    also: UUID | None = None,
    size: int = BOARD_SIZE,
) -> list[BoardRow]:
    """The first places of one age group in one week, and ``also`` wherever they are.

    Only students who are this age today, may log in, and are on the board by
    their own choice and their guardian's.
    """
    tenant, start = current_tenant(), week_start(back=weeks_back)
    total = func.sum(PointEntry.points)
    ranked = (
        select(
            PointEntry.user_id,
            total.label("points"),
            func.rank().over(order_by=total.desc()).label("place"),
            PointProfile.nick_word,
            PointProfile.nick_number,
        )
        .join(PointProfile, PointProfile.user_id == PointEntry.user_id)
        .where(
            PointEntry.tenant_id == tenant,
            PointEntry.earned_at >= start,
            PointEntry.earned_at < week_start(back=weeks_back - 1),
            PointProfile.on_board.is_(True),
            PointProfile.guardian_allows.is_(True),
            PointEntry.user_id.in_(aged(*group)),
            PointEntry.user_id.in_(active_ids()),
        )
        .group_by(PointEntry.user_id, PointProfile.nick_word, PointProfile.nick_number)
        .subquery()
    )
    rows = await session.execute(
        select(ranked)
        .where(or_(ranked.c.place <= size, ranked.c.user_id == also))
        # The same order on every page load, without saying who came first.
        .order_by(ranked.c.place, ranked.c.nick_word, ranked.c.nick_number)
    )
    found = [
        BoardRow(r.user_id, int(r.place), int(r.points), r.nick_word, r.nick_number) for r in rows
    ]
    # Many can share the last place: show ``size`` rows, plus the student.
    first = found[:size]
    return first + [r for r in found[size:] if r.user_id == also]
