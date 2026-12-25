"""Personal-data registry: export and erasure across modules (#159).

Each business module owns its tables, so each one says what personal data it
holds about a user and how to erase it. Modules register here (in their own
``privacy`` file); the account endpoints in ``auth`` call ``export_user_data``
and ``erase_user_data`` without importing any other module.

- An *exporter* returns JSON-ready data for one section of the export file
  (e.g. "orders"). Sections are sorted by name so the file is stable.
- An *eraser* deletes or anonymises the module's rows for the user. Records
  the law makes us keep (purchase records) are left in place: once the account
  itself is anonymised they no longer identify the person.

``edurima.handlers.register_privacy_modules`` imports every module's
``privacy`` file; ``create_app`` calls it at start-up.
"""

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

Exporter = Callable[[AsyncSession, UUID], Awaitable[Any]]
Eraser = Callable[[AsyncSession, UUID], Awaitable[None]]

_exporters: dict[str, Exporter] = {}
_erasers: dict[str, Eraser] = {}


def personal_data_exporter(section: str) -> Callable[[Exporter], Exporter]:
    """Register ``func(session, user_id)`` as the exporter of ``section``."""

    def decorator(func: Exporter) -> Exporter:
        _exporters[section] = func
        return func

    return decorator


def personal_data_eraser(name: str) -> Callable[[Eraser], Eraser]:
    """Register ``func(session, user_id)`` to erase a module's data for a user."""

    def decorator(func: Eraser) -> Eraser:
        _erasers[name] = func
        return func

    return decorator


async def export_user_data(session: AsyncSession, user_id: UUID) -> dict[str, Any]:
    """Collect every registered section for ``user_id``, sorted by section name."""
    return {section: await _exporters[section](session, user_id) for section in sorted(_exporters)}


async def erase_user_data(session: AsyncSession, user_id: UUID) -> list[str]:
    """Run every registered eraser for ``user_id``; return their names (for the log)."""
    for name in sorted(_erasers):
        await _erasers[name](session, user_id)
    return sorted(_erasers)


def as_json(value: Any) -> Any:
    """Make a column value JSON-ready: datetimes as ISO 8601, UUIDs as strings, lists too."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, list):
        return [as_json(item) for item in value]
    return value


def rows_to_json(rows: list[Any], fields: tuple[str, ...]) -> list[dict[str, Any]]:
    """Pick ``fields`` from each ORM row, converted with ``as_json``."""
    return [{field: as_json(getattr(row, field)) for field in fields} for row in rows]
