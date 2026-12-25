"""Rules of games (#406): what visitors see, saving, and the game's file.

A game file is code that we didn't review line by line, and children open it. So
it never runs as a part of our site: the response's policy (``play_policy``)
gives it an origin of its own, without our cookies and storage, and lets it
contact nobody. ``docs/games.md`` explains this to the people who make games.
"""

from collections.abc import AsyncIterator, Iterable
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.errors import BadRequestError, ConflictError, NotFoundError
from edurima.core.ids import new_id
from edurima.core.storage import ObjectStorage
from edurima.core.tenancy import current_tenant
from edurima.modules.games.models import Game

# One HTML file with its pictures and sounds inside. Phones download all of it.
MAX_BYTES = 10 * 1024 * 1024
CONTENT_TYPE = "text/html; charset=utf-8"


def play_policy(web_origins: Iterable[str]) -> str:
    """Content-Security-Policy of a game file.

    ``sandbox`` without ``allow-same-origin`` is the important word: the file has
    an origin of its own, even when somebody opens its address directly.
    """
    return "; ".join(
        (
            "sandbox allow-scripts allow-pointer-lock",
            "default-src 'none'",
            # Game engines build code while they run; it can do no more than the rest.
            "script-src 'unsafe-inline' 'unsafe-eval' data: blob:",
            "style-src 'unsafe-inline'",
            "img-src data: blob:",
            "media-src data: blob:",
            "font-src data:",
            "worker-src blob:",
            # Only what is inside the file: no server, ours included.
            "connect-src data: blob:",
            "form-action 'none'",
            "base-uri 'none'",
            f"frame-ancestors {' '.join(web_origins)}",
        )
    )


def version_of(game: Game) -> str:
    """A short word that changes with every new file; empty without one."""
    return game.file_key.rpartition("/")[2] if game.file_key else ""


# --- Visitors ------------------------------------------------------------------------------------
async def list_published(session: AsyncSession) -> list[Game]:
    """The published games, in the order the admin chose."""
    rows = await session.scalars(
        select(Game)
        .where(Game.tenant_id == current_tenant(), Game.published)
        .order_by(Game.position, Game.age_min, Game.id)
    )
    return list(rows)


async def get_published(session: AsyncSession, slug: str) -> Game:
    """One published game; a draft looks like it doesn't exist."""
    game = await session.scalar(
        select(Game).where(Game.tenant_id == current_tenant(), Game.slug == slug, Game.published)
    )
    if game is None:
        raise NotFoundError("Game not found.")
    return game


async def read_file(storage: ObjectStorage, game: Game) -> bytes:
    """The game's HTML.

    Raises:
        NotFoundError: No file yet.
    """
    found = await storage.read(game.file_key, max_bytes=MAX_BYTES) if game.file_key else None
    if found is None:
        raise NotFoundError("Game not found.")
    return found.data


# --- Admin ---------------------------------------------------------------------------------------
async def list_all(session: AsyncSession) -> list[Game]:
    """Every game, drafts included."""
    rows = await session.scalars(
        select(Game)
        .where(Game.tenant_id == current_tenant())
        .order_by(Game.subject.desc(), Game.position, Game.id)
    )
    return list(rows)


async def get_game(session: AsyncSession, game_id: UUID) -> Game:
    """One game of this tenant, locked for editing."""
    game = await session.scalar(
        select(Game).where(Game.tenant_id == current_tenant(), Game.id == game_id).with_for_update()
    )
    if game is None:
        raise NotFoundError("Game not found.")
    return game


async def save(session: AsyncSession, game: Game | None, fields: dict[str, Any]) -> Game:
    """Create a game, or change one.

    Raises:
        ConflictError: The address is taken (``slug_taken``), or it can't be
            published yet (``missing_file``, ``missing_summary``).
    """
    tenant = current_tenant()
    other = await session.scalar(
        select(Game.id).where(Game.tenant_id == tenant, Game.slug == fields["slug"])
    )
    if other is not None and (game is None or other != game.id):
        raise ConflictError("Another game already uses this address.", reason="slug_taken")
    if fields["published"]:
        if game is None or game.file_key is None:
            raise ConflictError("Upload the game's file first.", reason="missing_file")
        if not (fields["summary_en"] and fields["summary_ar"]):
            raise ConflictError("Add a summary in both languages first.", reason="missing_summary")
    if game is None:
        game = Game(tenant_id=tenant, file_name="", file_bytes=0)
        session.add(game)
    for name, value in fields.items():
        setattr(game, name, value)
    await session.flush()
    return game


async def receive_file(chunks: AsyncIterator[bytes]) -> bytes:
    """Read an upload, and stop as soon as it is too large.

    Raises:
        BadRequestError: Too large (``game_size``), or not an HTML page (``game_type``).
    """
    data = bytearray()
    async for chunk in chunks:
        data += chunk
        if len(data) > MAX_BYTES:
            raise BadRequestError("The file is too large.", reason="game_size")
    try:
        start = data[:2000].decode("utf-8-sig", errors="ignore").lstrip().lower()
        data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise BadRequestError("Upload an HTML file.", reason="game_type") from error
    # A zip or a picture chosen by mistake, or one part of a game without its page.
    if not start.startswith(("<!doctype html", "<html", "<!--")):
        raise BadRequestError("Upload an HTML file.", reason="game_type")
    return bytes(data)


async def set_file(storage: ObjectStorage, game: Game, name: str, data: bytes) -> str | None:
    """Store the file under a new key; returns the old key, to delete after the commit."""
    old = game.file_key
    key = f"tenants/{game.tenant_id}/games/{game.id}/{new_id().hex}"
    await storage.write(key, data, content_type=CONTENT_TYPE)
    game.file_key, game.file_name, game.file_bytes = key, name, len(data)
    return old
