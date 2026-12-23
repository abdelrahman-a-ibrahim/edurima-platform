"""Jitsi event webhook: join, leave and room events for attendance (#176).

The Jitsi server's prosody module ``event_sync_component`` (jitsi-contrib)
posts to ``<api_prefix>/events/...``; with ``api_prefix`` set to
``https://api.edurima.com/integrations/jitsi`` the paths below match. It sends
our shared secret as ``Authorization: Bearer <JITSI_WEBHOOK_SECRET>``.

Replies: 204 for every authenticated event, also ones we ignore (unknown room,
guest without a user id), because the module retries only on 5xx and a retry
would not change the answer. 401 for a missing or wrong token.
"""

import hmac
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response
from pydantic import BaseModel, ConfigDict, Field

from edurima.core.db.deps import WriteSession
from edurima.core.errors import UnauthorizedError
from edurima.core.logging import get_logger
from edurima.core.observability import WEBHOOK_REJECTIONS
from edurima.modules.auth.deps import AppSettings
from edurima.modules.cohorts import attendance

router = APIRouter(
    prefix="/integrations/jitsi/events", tags=["integrations"], include_in_schema=False
)
log = get_logger(__name__)

# Epoch seconds outside this range are treated as garbage, not dates.
_MIN_EPOCH = 1_577_836_800  # 2020-01-01


# ---------------------------------------------------------------------------
# Authentication: constant-time comparison of the shared bearer token.
# ---------------------------------------------------------------------------


def _check_token(
    settings: AppSettings, authorization: Annotated[str | None, Header()] = None
) -> None:
    """Raise UnauthorizedError unless the request carries our webhook secret."""
    expected = f"Bearer {settings.jitsi_webhook_secret.get_secret_value()}"
    if authorization is None or not hmac.compare_digest(authorization.encode(), expected.encode()):
        WEBHOOK_REJECTIONS.labels("jitsi").inc()
        raise UnauthorizedError()


Authenticated = Annotated[None, Depends(_check_token)]


# ---------------------------------------------------------------------------
# Payloads: only the fields we use; the module may send more.
# ---------------------------------------------------------------------------


class Occupant(BaseModel):
    """A person in the room. ``id`` is the user id from our join ticket."""

    model_config = ConfigDict(extra="ignore")
    id: str | None = None
    joined_at: int | None = None
    left_at: int | None = None


class OccupantEvent(BaseModel):
    """``muc-occupant-joined`` or ``muc-occupant-left``."""

    model_config = ConfigDict(extra="ignore")
    room_name: str = Field(max_length=200)
    occupant: Occupant


class RoomEvent(BaseModel):
    """``muc-room-created`` or ``muc-room-destroyed``."""

    model_config = ConfigDict(extra="ignore")
    room_name: str = Field(max_length=200)
    destroyed_at: int | None = None


def _when(epoch: int | None) -> datetime | None:
    """Epoch seconds to an aware UTC time; None when missing or implausible."""
    if epoch is None or epoch < _MIN_EPOCH or epoch > datetime.now(UTC).timestamp() + 86_400:
        return None
    return datetime.fromtimestamp(epoch, UTC)


def _user_id(raw: str | None) -> UUID | None:
    """The occupant's account id, or None for guests and malformed values."""
    try:
        return UUID(raw) if raw else None
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


async def _stay(session: WriteSession, event: OccupantEvent, *, leaving: bool) -> Response:
    """Record one join or leave; ignore events we can't attribute."""
    user_id = _user_id(event.occupant.id)
    joined = _when(event.occupant.joined_at)
    left = _when(event.occupant.left_at) if leaving else None
    if user_id is None or joined is None or (leaving and left is None):
        log.info("jitsi_event_ignored", reason="unattributable")
        return Response(status_code=204)
    stored = await attendance.record_stay(
        session, room_name=event.room_name, user_id=user_id, joined_at=joined, left_at=left
    )
    if not stored:
        log.info("jitsi_event_ignored", reason="unknown_room_or_user")
    return Response(status_code=204)


@router.post("/occupant/joined", status_code=204)
async def occupant_joined(
    _: Authenticated, event: OccupantEvent, session: WriteSession
) -> Response:
    """Someone entered a lecture room."""
    return await _stay(session, event, leaving=False)


@router.post("/occupant/left", status_code=204)
async def occupant_left(_: Authenticated, event: OccupantEvent, session: WriteSession) -> Response:
    """Someone left a lecture room (also creates the stay if the join was lost)."""
    return await _stay(session, event, leaving=True)


@router.post("/room/created", status_code=204)
async def room_created(_: Authenticated, event: RoomEvent) -> Response:
    """Nothing to store: the lecture already exists. Accepted so it isn't retried."""
    return Response(status_code=204)


@router.post("/room/destroyed", status_code=204)
async def room_destroyed(_: Authenticated, event: RoomEvent, session: WriteSession) -> Response:
    """The room closed: end every stay whose leave event never arrived."""
    closed_at = _when(event.destroyed_at) or datetime.now(UTC)
    await attendance.close_room(session, room_name=event.room_name, closed_at=closed_at)
    return Response(status_code=204)
