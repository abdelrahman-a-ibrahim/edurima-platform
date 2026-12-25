"""Attendance of live lectures from Jitsi join and leave events (#176).

The Jitsi server's ``event_sync`` prosody module posts an event when someone
joins or leaves a room (``webhook_router.py``). Each event names the room and
the person's user id, which comes from the signed join ticket (``live.py``), so
nobody can appear under another account by changing their display name.

Storage: one ``SessionAttendance`` row per stay. Reconnects add stays; the
report merges them into minutes attended. Events can repeat (the module
retries on errors) or get lost (it gives up after its retries), so:
- writes are idempotent: a stay is identified by (lecture, person, join time);
- a leave event carries the join time too, so it can create the stay if the
  join event was lost;
- when the room closes, stays still open are closed at that moment.

The report also flags overlapping stays of one account: two devices in the
room at once is the usual sign of a shared account.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.tenancy import current_tenant
from edurima.modules.auth.service import get_user_contacts
from edurima.modules.cohorts.live import join_window
from edurima.modules.cohorts.models import CohortSession, SessionAttendance
from edurima.modules.learning.service import list_cohort_members, list_enrollment_dates
from edurima.modules.points.service import award

# A reconnect can show the new stay a little before Jitsi drops the old one.
# Overlaps shorter than this are reconnects, not a second device.
OVERLAP_GRACE = timedelta(minutes=2)


# ---------------------------------------------------------------------------
# Writing events
# ---------------------------------------------------------------------------


async def _session_for_room(session: AsyncSession, room_name: str) -> CohortSession | None:
    """The lecture that owns a Jitsi room in the current tenant, if any.

    XMPP lower-cases room names, so the event's name is compared ignoring case.
    """
    return await session.scalar(
        select(CohortSession).where(
            CohortSession.tenant_id == current_tenant(),
            func.lower(CohortSession.room_name) == room_name.lower(),
        )
    )


async def record_stay(
    session: AsyncSession,
    *,
    room_name: str,
    user_id: UUID,
    joined_at: datetime,
    left_at: datetime | None,
) -> bool:
    """Store a join (``left_at`` None) or a leave event. Idempotent.

    Returns False when no lecture uses the room (a test room, or a lecture
    that was deleted) or the account no longer exists; the event is then ignored.
    """
    lecture = await _session_for_room(session, room_name)
    if lecture is None:
        return False
    # The id comes from our own signed ticket, but a ticket can outlive its
    # account (deleted user): skip it rather than fail on the foreign key.
    if user_id not in await get_user_contacts(session, {user_id}):
        return False
    # A clock glitch must not break the "left after join" rule; keep the stay open.
    if left_at is not None and left_at < joined_at:
        left_at = None
    stmt = insert(SessionAttendance).values(
        tenant_id=current_tenant(),
        session_id=lecture.id,
        user_id=user_id,
        joined_at=joined_at,
        left_at=left_at,
    )
    # A repeated join changes nothing; a leave fills in left_at and is never
    # undone by a late, repeated join.
    stmt = stmt.on_conflict_do_update(
        index_elements=["session_id", "user_id", "joined_at"],
        set_={
            "left_at": func.coalesce(stmt.excluded.left_at, SessionAttendance.left_at),
            "updated_at": func.now(),
        },
    )
    await session.execute(stmt)
    if left_at is not None:
        await _award_if_attended(session, lecture, user_id)
    return True


async def _award_if_attended(session: AsyncSession, lecture: CohortSession, user_id: UUID) -> None:
    """Points for a lecture (#377) once the closed stays add up to half its planned length."""
    rows = await session.execute(
        select(SessionAttendance.joined_at, SessionAttendance.left_at).where(
            SessionAttendance.tenant_id == current_tenant(),
            SessionAttendance.session_id == lecture.id,
            SessionAttendance.user_id == user_id,
            SessionAttendance.left_at.is_not(None),
        )
    )
    stays = [(joined, left) for joined, left in rows]
    if stays and merge_stays(stays, datetime.now(UTC)).minutes * 2 >= lecture.duration_minutes:
        await award(session, user_id, "lecture", lecture.id)


async def close_room(session: AsyncSession, *, room_name: str, closed_at: datetime) -> int:
    """Close every stay still open in a room that Jitsi destroyed.

    Covers leave events that were lost. Returns how many stays were closed.
    """
    lecture = await _session_for_room(session, room_name)
    if lecture is None:
        return 0
    closed = await session.scalars(
        update(SessionAttendance)
        .where(
            SessionAttendance.tenant_id == current_tenant(),
            SessionAttendance.session_id == lecture.id,
            SessionAttendance.left_at.is_(None),
            SessionAttendance.joined_at <= closed_at,
        )
        .values(left_at=closed_at, updated_at=func.now())
        .returning(SessionAttendance.user_id)
    )
    users = list(closed)
    for user_id in set(users):
        await _award_if_attended(session, lecture, user_id)
    return len(users)


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class StayTotals:
    """One person's stays in one lecture, merged."""

    first_joined_at: datetime
    last_left_at: datetime | None
    minutes: int
    joins: int
    # Two stays at the same time for longer than OVERLAP_GRACE.
    overlapping: bool
    in_room: bool


def merge_stays(
    stays: Iterable[tuple[datetime, datetime | None]], open_until: datetime
) -> StayTotals:
    """Merge one person's (joined_at, left_at) stays into totals.

    An open stay (left_at None) counts until ``open_until``: the lecture's end,
    or now while it runs. Overlapping stays count once.
    """
    ordered = sorted(stays, key=lambda s: s[0])
    if not ordered:
        raise ValueError("no stays")
    total = timedelta()
    overlapping = False
    # Running merged interval.
    cur_start, cur_end = None, None
    for joined, left in ordered:
        end = left if left is not None else max(open_until, joined)
        if cur_end is not None and joined < cur_end:
            # Same time in the room twice: a reconnect if short, else a second device.
            if min(end, cur_end) - joined > OVERLAP_GRACE:
                overlapping = True
            cur_end = max(cur_end, end)
            continue
        if cur_start is not None and cur_end is not None:
            total += cur_end - cur_start
        cur_start, cur_end = joined, end
    if cur_start is not None and cur_end is not None:
        total += cur_end - cur_start
    lefts = [left for _, left in ordered]
    in_room = any(left is None for left in lefts)
    return StayTotals(
        first_joined_at=ordered[0][0],
        last_left_at=None if in_room else max(left for left in lefts if left is not None),
        minutes=int(total.total_seconds() // 60),
        joins=len(ordered),
        overlapping=overlapping,
        in_room=in_room,
    )


@dataclass(frozen=True)
class AttendanceRow:
    """One line of a lecture's attendance report."""

    user_id: UUID
    name: str
    email: str
    # False for staff and for students who joined but are no longer enrolled.
    enrolled: bool
    attended: bool
    totals: StayTotals | None


async def attendance_report(
    session: AsyncSession, lecture: CohortSession, now: datetime | None = None
) -> list[AttendanceRow]:
    """Every enrolled student (present or absent) plus anyone else who joined.

    Order: enrolled students first, then others; each group by name.
    """
    now = now or datetime.now(UTC)
    rows = await session.execute(
        select(
            SessionAttendance.user_id, SessionAttendance.joined_at, SessionAttendance.left_at
        ).where(
            SessionAttendance.tenant_id == current_tenant(),
            SessionAttendance.session_id == lecture.id,
        )
    )
    stays: dict[UUID, list[tuple[datetime, datetime | None]]] = {}
    for user_id, joined, left in rows:
        stays.setdefault(user_id, []).append((joined, left))

    # Open stays end when the lecture ended (lost leave events), else now.
    open_until = lecture.ended_at or now
    members = set(await list_cohort_members(session, lecture.cohort_id))
    contacts = await get_user_contacts(session, members | set(stays))
    report = []
    for user_id in members | set(stays):
        contact = contacts.get(user_id)
        mine = stays.get(user_id)
        report.append(
            AttendanceRow(
                user_id=user_id,
                name=contact.full_name if contact else "",
                email=contact.email if contact else "",
                enrolled=user_id in members,
                attended=mine is not None,
                totals=merge_stays(mine, open_until) if mine else None,
            )
        )
    report.sort(key=lambda r: (not r.enrolled, r.name.casefold(), r.email))
    return report


# ---------------------------------------------------------------------------
# One student (#378)
# ---------------------------------------------------------------------------

# "unknown": the time has passed, but nobody started the lecture and the student
# never joined it, so it may not have taken place. We don't call that an absence.
LectureState = Literal["coming", "open", "attended", "missed", "cancelled", "unknown"]


@dataclass(frozen=True)
class StudentLecture:
    """One lecture of a student's group, and whether they were there."""

    id: UUID
    cohort_id: UUID
    position: int
    title_en: str
    title_ar: str
    starts_at: datetime
    duration_minutes: int
    state: LectureState
    # Minutes in the room; 0 when they never joined.
    minutes: int


def _state(lecture: CohortSession, joined: bool, window: str) -> LectureState:
    """Where a lecture stands for one student; ``window`` is the join window's reason."""
    if window == "cancelled":
        return "cancelled"
    if window == "not_open_yet":
        return "coming"
    if window == "open":
        return "open"
    if joined:
        return "attended"
    return "unknown" if lecture.status == "scheduled" else "missed"


async def lectures_of(
    session: AsyncSession, settings: Settings, user_id: UUID, now: datetime | None = None
) -> list[StudentLecture]:
    """Every lecture of the student's groups, by time."""
    places = {user_id: await list_enrollment_dates(session, user_id)}
    return (await lectures_of_many(session, settings, places, now))[user_id]


async def lectures_of_many(
    session: AsyncSession,
    settings: Settings,
    places: dict[UUID, dict[UUID, datetime]],
    now: datetime | None = None,
) -> dict[UUID, list[StudentLecture]]:
    """The lectures of several students, by time, with two queries (#384).

    ``places`` says since when each student is in which groups. Lectures that were
    over before a student got their place are left out: they are not absences.
    """
    now = now or datetime.now(UTC)
    lectures = list(
        await session.scalars(
            select(CohortSession)
            .where(
                CohortSession.tenant_id == current_tenant(),
                CohortSession.cohort_id.in_({c for mine in places.values() for c in mine}),
            )
            .order_by(CohortSession.starts_at, CohortSession.position)
        )
    )
    rows = await session.execute(
        select(
            SessionAttendance.user_id,
            SessionAttendance.session_id,
            SessionAttendance.joined_at,
            SessionAttendance.left_at,
        ).where(
            SessionAttendance.tenant_id == current_tenant(),
            SessionAttendance.user_id.in_(places),
            SessionAttendance.session_id.in_([x.id for x in lectures]),
        )
    )
    stays: dict[tuple[UUID, UUID], list[tuple[datetime, datetime | None]]] = {}
    for user_id, session_id, joined, left in rows:
        stays.setdefault((user_id, session_id), []).append((joined, left))
    return {
        user_id: [
            _student_lecture(lecture, stays.get((user_id, lecture.id)), settings, now)
            for lecture in lectures
            if lecture.cohort_id in since
            and ((user_id, lecture.id) in stays or _planned_end(lecture) > since[lecture.cohort_id])
        ]
        for user_id, since in places.items()
    }


def _planned_end(lecture: CohortSession) -> datetime:
    """When the lecture ends if nobody ends it."""
    return lecture.starts_at + timedelta(minutes=lecture.duration_minutes)


def _student_lecture(
    lecture: CohortSession,
    mine: list[tuple[datetime, datetime | None]] | None,
    settings: Settings,
    now: datetime,
) -> StudentLecture:
    """One lecture for a student who was in the room at these times."""
    # A lost leave event must not count for hours: stop at the end of the lecture.
    open_until = lecture.ended_at or min(now, _planned_end(lecture))
    return StudentLecture(
        id=lecture.id,
        cohort_id=lecture.cohort_id,
        position=lecture.position,
        title_en=lecture.title_en,
        title_ar=lecture.title_ar,
        starts_at=lecture.starts_at,
        duration_minutes=lecture.duration_minutes,
        state=_state(lecture, mine is not None, join_window(lecture, settings, now).reason),
        minutes=merge_stays(mine, open_until).minutes if mine else 0,
    )
