"""Games in Edurima NextGen (#406): public pages, the game files, and the admin's endpoints."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from edurima.core.config import Settings
from edurima.core.db.deps import ReadSession, WriteSession
from edurima.core.storage import Storage
from edurima.modules.admin.service import changed, snapshot
from edurima.modules.admin.service import record as audit
from edurima.modules.auth.deps import (
    AppSettings,
    Principal,
    client_ip,
    enforce_rate_limit,
    require_role,
)
from edurima.modules.games import service
from edurima.modules.games.models import Game
from edurima.modules.games.schemas import AdminGameOut, GameDetailOut, GameIn, GameOut

router = APIRouter(tags=["games"])
AdminUser = Annotated[Principal, Depends(require_role("admin"))]

FIELDS = tuple(GameIn.model_fields)
# A game is up to 10 MB, so its address can't be called without end.
PLAYS_PER_MINUTE = 60
HTML: dict[int | str, dict[str, Any]] = {
    200: {"content": {"text/html": {}}, "description": "The game"}
}


def _file(settings: Settings, data: bytes, cache: str) -> Response:
    """A game file with the policy that isolates it."""
    return Response(
        data,
        media_type=service.CONTENT_TYPE,
        headers={
            "Content-Security-Policy": service.play_policy(settings.cors_origins),
            "Cache-Control": cache,
        },
    )


# --- Visitors ------------------------------------------------------------------------------------
@router.get("/catalog/games")
async def list_games(session: ReadSession) -> list[GameOut]:
    """The published games; the pages group them by subject and age."""
    games = await service.list_published(session)
    return [GameOut.model_validate(g, from_attributes=True) for g in games]


@router.get("/catalog/games/{slug}")
async def get_game(slug: str, session: ReadSession) -> GameDetailOut:
    """One game with how to play it."""
    game = await service.get_published(session, slug)
    card = GameOut.model_validate(game, from_attributes=True)
    return GameDetailOut(
        **card.model_dump(),
        how_en=game.how_en,
        how_ar=game.how_ar,
        version=service.version_of(game),
    )


@router.get("/games/{slug}/play", response_class=Response, responses=HTML)
async def play_game(
    slug: str, request: Request, session: ReadSession, storage: Storage, settings: AppSettings
) -> Response:
    """The game itself, for the frame on its page."""
    ip = client_ip(request, settings)
    await enforce_rate_limit(
        request, f"game-play:ip:{ip}", limit=PLAYS_PER_MINUTE, window_seconds=60
    )
    data = await service.read_file(storage, await service.get_published(session, slug))
    return _file(settings, data, "public, max-age=300")


# --- Admin ---------------------------------------------------------------------------------------
def _admin_out(game: Game) -> AdminGameOut:
    """A game with its file."""
    return AdminGameOut(
        **{name: getattr(game, name) for name in FIELDS},
        id=game.id,
        file_name=game.file_name,
        file_bytes=game.file_bytes,
        version=service.version_of(game),
    )


async def _log(
    session: AsyncSession,
    request: Request,
    user: Principal,
    action: str,
    game: Game,
    **sides: dict[str, Any],
) -> None:
    """One line in the audit log."""
    await audit(
        session, request, user, action=action, target_type="game", target_id=game.id, **sides
    )


@router.get("/admin/games", tags=["admin"])
async def admin_list_games(_: AdminUser, session: ReadSession) -> list[AdminGameOut]:
    """Every game, drafts included."""
    return [_admin_out(g) for g in await service.list_all(session)]


@router.post("/admin/games", status_code=status.HTTP_201_CREATED, tags=["admin"])
async def admin_create_game(
    body: GameIn, request: Request, user: AdminUser, session: WriteSession
) -> AdminGameOut:
    """Add a game, as a draft; its file comes next. Audited."""
    game = await service.save(session, None, body.model_dump())
    await _log(session, request, user, "game.create", game, after=snapshot(game, FIELDS))
    return _admin_out(game)


@router.get("/admin/games/{game_id}", tags=["admin"])
async def admin_get_game(game_id: UUID, _: AdminUser, session: ReadSession) -> AdminGameOut:
    """One game."""
    return _admin_out(await service.get_game(session, game_id))


@router.put("/admin/games/{game_id}", tags=["admin"])
async def admin_save_game(
    game_id: UUID, body: GameIn, request: Request, user: AdminUser, session: WriteSession
) -> AdminGameOut:
    """Change, publish or hide a game. Audited."""
    game = await service.get_game(session, game_id)
    old = snapshot(game, FIELDS)
    await service.save(session, game, body.model_dump())
    before, after = changed(old, snapshot(game, FIELDS))
    if after:
        await _log(session, request, user, "game.update", game, before=before, after=after)
    return _admin_out(game)


@router.put(
    "/admin/games/{game_id}/file",
    tags=["admin"],
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"text/html": {"schema": {"type": "string"}}},
        }
    },
)
async def admin_upload_game(
    game_id: UUID,
    name: Annotated[str, Query(min_length=1, max_length=200)],
    request: Request,
    user: AdminUser,
    session: WriteSession,
    storage: Storage,
) -> AdminGameOut:
    """Upload the game's HTML file, or a newer one. Audited."""
    game = await service.get_game(session, game_id)
    data = await service.receive_file(request.stream())
    old = await service.set_file(storage, game, name, data)
    await _log(session, request, user, "game.upload", game, after=snapshot(game, ["file_name"]))
    await session.commit()
    # Only now does nothing point at the old file any more.
    if old:
        await storage.delete(old)
    return _admin_out(game)


@router.get("/admin/games/{game_id}/play", tags=["admin"], response_class=Response, responses=HTML)
async def admin_play_game(
    game_id: UUID, _: AdminUser, session: ReadSession, storage: Storage, settings: AppSettings
) -> Response:
    """Try a game before publishing it."""
    data = await service.read_file(storage, await service.get_game(session, game_id))
    return _file(settings, data, "no-store")


@router.delete("/admin/games/{game_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["admin"])
async def admin_delete_game(
    game_id: UUID, request: Request, user: AdminUser, session: WriteSession, storage: Storage
) -> None:
    """Remove a game and its file. Audited."""
    game = await service.get_game(session, game_id)
    key = game.file_key
    await _log(session, request, user, "game.delete", game, before=snapshot(game, FIELDS))
    await session.delete(game)
    await session.commit()
    if key:
        await storage.delete(key)
