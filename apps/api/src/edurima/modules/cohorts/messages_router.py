"""Messages to the students of a group (#433).

An admin or an instructor of the group writes once: every student gets it by
email, and it stays on the group's card for those who join later. Students read;
they can't answer here.
"""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import get_settings
from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.errors import ConflictError, NotFoundError
from edurima.core.queue.jobs import enqueue_job
from edurima.core.tenancy import current_tenant
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import CurrentUser
from edurima.modules.auth.service import get_readers, get_user_contact
from edurima.modules.catalog.service import get_courses
from edurima.modules.cohorts.access import ensure_access, ensure_teaches
from edurima.modules.cohorts.models import Cohort, CohortMessage
from edurima.modules.learning.service import list_cohort_members

router = APIRouter(tags=["live sessions"])
# Every message is one email per student, and the relay has a daily limit.
MAX_PER_DAY = 3
# Nobody reads the emails of a group that isn't there yet or was called off.
CLOSED = ("draft", "cancelled")
# How many of the newest messages a card shows.
SHOWN = 20


class CohortMessageOut(BaseModel):
    """One message; ``body`` is plain text with line breaks."""

    id: UUID
    title: str
    body: str
    author: str
    sent_at: datetime


class CohortMessageIn(BaseModel):
    """What to send."""

    # One line: it is the subject of the email.
    title: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=3, max_length=120, pattern=r"^[^\x00-\x1f]+$"
        ),
    ]
    body: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=3000, pattern=r"^[^\x00]+$"
        ),
    ]


async def messages_of(
    session: AsyncSession, cohort_ids: Sequence[UUID]
) -> dict[UUID, list[CohortMessageOut]]:
    """The newest messages of many groups in one query (the caller checked access)."""
    place = func.row_number().over(
        partition_by=CohortMessage.cohort_id,
        order_by=(CohortMessage.created_at.desc(), CohortMessage.id),
    )
    newest = (
        select(CohortMessage.id, place.label("place"))
        .where(
            CohortMessage.tenant_id == current_tenant(),
            CohortMessage.cohort_id.in_(cohort_ids),
            CohortMessage.deleted_at.is_(None),
        )
        .subquery()
    )
    rows = await session.scalars(
        select(CohortMessage)
        .join(newest, newest.c.id == CohortMessage.id)
        .where(newest.c.place <= SHOWN)
        .order_by(newest.c.place)
    )
    out: dict[UUID, list[CohortMessageOut]] = {}
    for row in rows:
        out.setdefault(row.cohort_id, []).append(
            CohortMessageOut(
                id=row.id,
                title=row.title,
                body=row.body,
                author=row.author_name,
                sent_at=row.created_at,
            )
        )
    return out


async def _list(session: AsyncSession, cohort_id: UUID) -> list[CohortMessageOut]:
    """One group's messages."""
    return (await messages_of(session, [cohort_id])).get(cohort_id, [])


async def _email(session: AsyncSession, cohort: Cohort, message: CohortMessage) -> int:
    """One email per student of the group; returns how many."""
    course = (await get_courses(session, {cohort.course_id}))[cohort.course_id]
    readers = await get_readers(session, set(await list_cohort_members(session, cohort.id)))
    for user_id, reader in readers.items():
        arabic = reader.locale == "ar"
        await enqueue_job(
            session,
            "notifications.send_group_message",
            {
                "user_id": str(user_id),
                "email": reader.email,
                "name": reader.name,
                "locale": reader.locale,
                "student": reader.student,
                "course_title": course.title_ar if arabic else course.title_en,
                "cohort_name": cohort.name_ar if arabic else cohort.name_en,
                "author": message.author_name,
                "title": message.title,
                "body": message.body,
                "link": f"{get_settings().web_base_url}/{reader.locale}/dashboard",
            },
            tenant_id=current_tenant(),
            dedupe_key=f"message:{message.id}:{user_id}",
        )
    return len(readers)


@router.get("/cohorts/{cohort_id}/messages")
async def group_messages(
    cohort_id: UUID, user: CurrentUser, session: ReadSession
) -> list[CohortMessageOut]:
    """The group's messages, newest first, for its students and staff."""
    await ensure_access(session, user, cohort_id)
    return await _list(session, cohort_id)


@router.put("/cohorts/{cohort_id}/messages/{message_id}")
async def send_group_message(
    cohort_id: UUID,
    message_id: UUID,
    body: CohortMessageIn,
    user: CurrentUser,
    request: Request,
    session: WriteSession,
) -> list[CohortMessageOut]:
    """Email the students and keep the message (staff of the group only); audited.

    The browser chooses the id, so a second click sends nothing.
    """
    await ensure_teaches(session, user, cohort_id)
    # Locked: two messages at once are counted one after the other.
    cohort = await session.scalar(
        select(Cohort)
        .where(Cohort.tenant_id == current_tenant(), Cohort.id == cohort_id)
        .with_for_update()
    )
    if cohort is None:
        raise NotFoundError("Cohort not found.")
    known = await session.get(CohortMessage, message_id)
    if known is not None:
        if known.cohort_id != cohort_id:
            raise NotFoundError("Message not found.")
        return await _list(session, cohort_id)
    if cohort.status in CLOSED:
        raise ConflictError("This group has no students to write to.", reason="group_closed")
    sent = await session.scalar(
        select(func.count(CohortMessage.id)).where(
            CohortMessage.tenant_id == current_tenant(),
            CohortMessage.cohort_id == cohort_id,
            CohortMessage.created_at > datetime.now(UTC) - timedelta(days=1),
        )
    )
    if (sent or 0) >= MAX_PER_DAY:
        raise ConflictError("Too many messages today.", reason="messages_today")

    author = await get_user_contact(session, user.user_id)
    message = CohortMessage(
        id=message_id,
        tenant_id=cohort.tenant_id,
        cohort_id=cohort.id,
        author_id=user.user_id if author else None,
        author_name=author.full_name if author else "Edurima",
        title=body.title,
        body=body.body.replace("\r\n", "\n"),
    )
    session.add(message)
    await session.flush()
    emails = await _email(session, cohort, message)
    await audit(
        session,
        request,
        user,
        action="cohort.message",
        target_type="cohort",
        target_id=cohort.id,
        after={"title": message.title, "emails": emails},
    )
    return await _list(session, cohort_id)


@router.delete("/cohorts/{cohort_id}/messages/{message_id}")
async def delete_group_message(
    cohort_id: UUID, message_id: UUID, user: CurrentUser, request: Request, session: WriteSession
) -> list[CohortMessageOut]:
    """Take a message off the group's card (staff of the group only); audited.

    The emails can't be taken back.
    """
    await ensure_teaches(session, user, cohort_id)
    message = await session.scalar(
        select(CohortMessage).where(
            CohortMessage.tenant_id == current_tenant(),
            CohortMessage.cohort_id == cohort_id,
            CohortMessage.id == message_id,
            CohortMessage.deleted_at.is_(None),
        )
    )
    if message is None:
        raise NotFoundError("Message not found.")
    # The row stays, so deleting makes no room for another message that day.
    message.deleted_at, message.body = datetime.now(UTC), ""
    await session.flush()
    await audit(
        session,
        request,
        user,
        action="cohort.message_delete",
        target_type="cohort",
        target_id=cohort_id,
        before={"title": message.title},
    )
    return await _list(session, cohort_id)
