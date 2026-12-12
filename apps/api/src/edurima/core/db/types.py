"""Reusable column types and constraint helpers.

Enumerations are stored as short strings guarded by CHECK constraints rather
than native PostgreSQL ENUM types: adding a value is a simple, non-locking
migration, and the schema stays portable across PostgreSQL hosts (CloudNativePG,
RDS, Aurora).
"""

from collections.abc import Iterable

from sqlalchemy import CheckConstraint
from sqlalchemy.dialects.postgresql import CITEXT

# Case-insensitive text: "Ahmed@Mail.com" and "ahmed@mail.com" are the same email.
CaseInsensitiveText = CITEXT


def one_of(column: str, values: Iterable[str], name: str) -> CheckConstraint:
    """Return a CHECK constraint limiting ``column`` to ``values``.

    Args:
        column: Column name.
        values: Allowed string values.
        name: Short constraint name (prefixed automatically by the naming convention).
    """
    allowed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=name)
