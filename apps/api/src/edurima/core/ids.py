"""Identifier generation.

All primary keys are UUIDv7: time-ordered (index-friendly, like auto-increment)
but globally unique and safe to expose in URLs, with no central sequence that
would become a bottleneck when the database is scaled out or sharded.
"""

from uuid import UUID

from uuid_utils.compat import uuid7


def new_id() -> UUID:
    """Return a new UUIDv7 as a standard-library ``uuid.UUID``."""
    return uuid7()
