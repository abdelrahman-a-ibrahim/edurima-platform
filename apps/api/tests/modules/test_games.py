"""Games in Edurima NextGen (#406): who sees them, what a file may do, and the admin's rules."""

import asyncio
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from edurima.core.config import Settings
from edurima.core.storage import MemoryStorage
from edurima.main import create_app
from edurima.modules.admin.models import AuditEntry
from edurima.modules.games import service
from tests.conftest import requires_db
from tests.modules.test_auth import _ensure_default_tenant
from tests.modules.test_billing import _admin_headers, _db, app_settings
from tests.modules.test_waitlist import make_student

pytestmark = requires_db

__all__ = ["app_settings", "make_student"]  # fixtures, re-used

PAGE = "<!doctype html><title>Robot</title><p>أهلًا</p><script>1</script>"


@pytest.fixture
def admin(app_settings: Settings) -> Iterator[TestClient]:  # noqa: F811
    """A client that sends an admin's login."""
    asyncio.run(_ensure_default_tenant())
    with TestClient(create_app(app_settings), headers=_admin_headers(app_settings)) as client:
        yield client


def _body(**extra: Any) -> dict[str, Any]:
    """A game as the form sends it."""
    return {
        "slug": f"robot-{uuid4().hex[:8]}",
        "subject": "programming",
        "age_min": 9,
        "age_max": 11,
        "title_en": "Robot path",
        "title_ar": "طريق الروبوت",
        "summary_en": "Give the robot its orders.",
        "summary_ar": "أعطِ الروبوت أوامره.",
        **extra,
    }


def _new(admin: TestClient, **extra: Any) -> dict[str, Any]:
    """A draft."""
    made = admin.post("/admin/games", json=_body(**extra))
    assert made.status_code == 201, made.text
    return made.json()  # type: ignore[no-any-return]


def _upload(admin: TestClient, game: dict[str, Any], page: str | bytes = PAGE) -> Any:
    """Send the file."""
    data = page.encode() if isinstance(page, str) else page
    return admin.put(
        f"/admin/games/{game['id']}/file",
        params={"name": "robot.html"},
        content=data,
        headers={"Content-Type": "text/html"},
    )


def _save(admin: TestClient, game: dict[str, Any], **changes: Any) -> Any:
    """Save the form."""
    body = {k: v for k, v in game.items() if k not in ("id", "file_name", "file_bytes", "version")}
    return admin.put(f"/admin/games/{game['id']}", json={**body, **changes})


def _slugs(client: TestClient) -> list[str]:
    """What visitors see."""
    return [g["slug"] for g in client.get("/catalog/games").json()]


def test_from_draft_to_played(admin: TestClient) -> None:
    game = _new(admin)
    # Nothing to play yet, so it can't be published.
    assert _save(admin, game, published=True).json()["reason"] == "missing_file"
    game = _upload(admin, game).json()
    assert (game["file_name"], game["file_bytes"]) == ("robot.html", len(PAGE.encode()))

    # A draft: the admin plays it, a visitor can't find it.
    assert admin.get(f"/admin/games/{game['id']}/play").text == PAGE
    assert game["slug"] not in _slugs(admin)
    for path in (f"/catalog/games/{game['slug']}", f"/games/{game['slug']}/play"):
        assert admin.get(path).status_code == 404

    assert _save(admin, game, published=True).status_code == 200
    assert game["slug"] in _slugs(admin)
    page = admin.get(f"/catalog/games/{game['slug']}").json()
    assert page["title_ar"] == "طريق الروبوت" and page["version"] == game["version"]
    assert "file_key" not in page
    played = admin.get(f"/games/{game['slug']}/play")
    assert played.text == PAGE and played.headers["content-type"].startswith("text/html")


def test_the_file_is_isolated(admin: TestClient) -> None:
    game = _new(admin)
    _upload(admin, game)
    _save(admin, game, published=True)
    for path in (f"/games/{game['slug']}/play", f"/admin/games/{game['id']}/play"):
        headers = admin.get(path).headers
        # One policy only: a second one would add its own rules.
        [policy] = headers.get_list("content-security-policy")
        rules = dict(rule.split(" ", 1) for rule in policy.split("; "))
        assert "allow-same-origin" not in rules["sandbox"]
        assert "allow-top-navigation" not in rules["sandbox"]
        assert rules["default-src"] == "'none'" and rules["connect-src"] == "data: blob:"
        assert not [r for r in policy.split() if r.startswith("http") and "localhost" not in r]
        # Only our own pages may frame it.
        assert rules["frame-ancestors"].split() == admin.app.state.settings.cors_origins  # type: ignore[attr-defined]
        assert "x-frame-options" not in headers
    # Everything else is as strict as before.
    other = admin.get("/catalog/games").headers
    assert other["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in other["content-security-policy"]


def test_a_newer_file_replaces_the_old_one(admin: TestClient) -> None:
    storage = admin.app.state.storage  # type: ignore[attr-defined]
    assert isinstance(storage, MemoryStorage)
    game = _new(admin)
    first = _upload(admin, game).json()["version"]
    second = _upload(admin, game, PAGE + "<!-- 2 -->").json()["version"]
    assert first != second
    assert admin.get(f"/admin/games/{game['id']}/play").text.endswith("<!-- 2 -->")
    kept = [key for key in storage.objects if f"/games/{game['id']}/" in key]
    assert len(kept) == 1 and kept[0].endswith(second)
    # Deleting the game deletes its file.
    assert admin.delete(f"/admin/games/{game['id']}").status_code == 204
    assert not [key for key in storage.objects if f"/games/{game['id']}/" in key]
    assert admin.get(f"/admin/games/{game['id']}").status_code == 404


@pytest.mark.parametrize(
    ("page", "reason"),
    [
        (b"PK\x03\x04 a zip file", "game_type"),
        (b"\xff\xd8\xff\xe0 a picture", "game_type"),
        (b"console.log('only a script')", "game_type"),
        (b"", "game_type"),
        (b"<!doctype html>" + b"a" * service.MAX_BYTES, "game_size"),
    ],
)
def test_only_one_page_that_fits(admin: TestClient, page: bytes, reason: str) -> None:
    game = _new(admin)
    refused = _upload(admin, game, page)
    assert refused.status_code == 400 and refused.json()["reason"] == reason
    assert admin.get(f"/admin/games/{game['id']}").json()["file_name"] == ""


def test_rules_of_the_form(admin: TestClient) -> None:
    game = _new(admin)
    assert (
        admin.post("/admin/games", json=_body(slug=game["slug"])).json()["reason"] == "slug_taken"
    )
    assert admin.post("/admin/games", json=_body(age_min=12)).status_code == 422
    assert admin.post("/admin/games", json=_body(age_max=18)).status_code == 422
    _upload(admin, game)
    empty = _save(admin, game, published=True, summary_ar=" ")
    assert empty.status_code == 409 and empty.json()["reason"] == "missing_summary"


def test_the_order_is_the_admins(admin: TestClient) -> None:
    made = []
    for position in (2, 1):
        game = _new(admin, position=position)
        _upload(admin, game)
        _save(admin, game, published=True)
        made.append(game["slug"])
    assert [s for s in _slugs(admin) if s in made] == made[::-1]


def test_every_change_is_in_the_audit_log(admin: TestClient) -> None:
    game = _new(admin)
    _upload(admin, game)
    _save(admin, game, position=7)
    admin.delete(f"/admin/games/{game['id']}")
    query = select(AuditEntry.action).where(AuditEntry.target_id == game["id"])
    actions = list(_db(lambda s: s.scalars(query.order_by(AuditEntry.id))))
    assert actions == ["game.create", "game.upload", "game.update", "game.delete"]


def test_only_admins(make_student: Any) -> None:  # noqa: F811
    client = make_student().client
    game = uuid4()
    assert client.get("/admin/games").status_code == 403
    assert client.post("/admin/games", json=_body()).status_code == 403
    assert client.get(f"/admin/games/{game}/play").status_code == 403
    assert client.put(f"/admin/games/{game}/file?name=a", content=b"x").status_code == 403
    assert client.delete(f"/admin/games/{game}").status_code == 403
