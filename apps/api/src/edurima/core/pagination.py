"""Cursor (keyset) pagination helpers.

Cursors are opaque, URL-safe strings encoding the last item's UUIDv7. Because
UUIDv7 is time-ordered, "id greater than cursor" means "created after", which
makes pagination stable and fast on very large tables.
"""

import base64
import binascii
from dataclasses import dataclass, field
from uuid import UUID

from edurima.core.errors import BadRequestError


@dataclass
class Page[T]:
    """One page of results plus the cursor for the next page (None at the end)."""

    items: list[T] = field(default_factory=list)
    next_cursor: str | None = None


def encode_cursor(last_id: UUID) -> str:
    """Encode the last seen id as an opaque URL-safe cursor."""
    return base64.urlsafe_b64encode(last_id.bytes).decode().rstrip("=")


def decode_cursor(cursor: str) -> UUID:
    """Decode a cursor produced by ``encode_cursor``.

    Raises:
        BadRequestError: The cursor is malformed (clients must not build cursors).
    """
    try:
        # Restore the base64 padding stripped by encode_cursor.
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        return UUID(bytes=raw)
    except (binascii.Error, ValueError) as exc:
        raise BadRequestError("Invalid pagination cursor.") from exc
