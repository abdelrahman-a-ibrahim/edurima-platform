"""The launch checks (#126): they must find what is wrong, not only print "ok"."""

from pathlib import Path

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from edurima import preflight
from edurima.core.config import Settings
from edurima.core.errors import BadRequestError
from edurima.modules.billing.providers.registry import get_provider
from edurima.preflight import Finding, Status
from tests.conftest import _ADMIN_URL, TEST_DATABASE_URL, requires_db

MIGRATIONS = Path(__file__).parents[1] / "migrations"


def by_status(findings: list[Finding], status: Status) -> str:
    """The details of every finding with this status, as one text."""
    return "\n".join(f.detail for f in findings if f.status == status)


def test_the_example_instapay_address_stops_the_launch() -> None:
    assert "INSTAPAY_HANDLE" in by_status(preflight.check_settings(Settings()), "fail")
    empty = preflight.check_settings(Settings(instapay_handle=" "))
    assert "INSTAPAY_HANDLE" in by_status(empty, "fail")
    ours = preflight.check_settings(Settings(instapay_handle="academy@instapay"))
    assert not by_status(ours, "fail")


def test_production_never_shows_the_example_instapay_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("INSTAPAY_HANDLE", raising=False)
    # model_copy skips the other production checks, which are not the subject here.
    prod = Settings().model_copy(update={"edurima_env": "prod"})
    with pytest.raises(BadRequestError):
        get_provider("instapay", prod)
    ours = prod.model_copy(update={"instapay_handle": "academy@instapay"})
    assert get_provider("instapay", ours).name == "instapay"
    # Local development keeps working with the example.
    assert get_provider("instapay", Settings()).name == "instapay"


async def test_a_broken_service_fails_without_hiding_the_others(
    capsys: pytest.CaptureFixture[str],
) -> None:
    async def broken() -> list[Finding]:
        raise OSError("postgresql://user:hunter2@db")

    async def fine() -> list[Finding]:
        return [Finding("ok", "works"), Finding("warn", "off")]

    assert not await preflight.run({"one": broken, "two": fine})
    out = capsys.readouterr().out
    assert "FAIL  one" in out and "two: works" in out
    # The text of an error may hold a password.
    assert "hunter2" not in out
    # A warning alone does not stop the launch.
    assert await preflight.run({"two": fine})


@requires_db
async def test_database_role_and_row_level_security() -> None:
    """Fine as the ordinary role; the superuser and an unprotected table are found."""
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.connect() as connection:
        sessions = async_sessionmaker(connection)
        good = await preflight.check_database(sessions, MIGRATIONS)
        assert not by_status(good, "fail")
        # In a transaction that is rolled back.
        await connection.execute(text("CREATE TABLE forgotten (tenant_id uuid)"))
        assert "forgotten" in by_status(
            await preflight.check_database(sessions, MIGRATIONS), "fail"
        )
        await connection.rollback()
    await engine.dispose()

    engine = create_async_engine(_ADMIN_URL)
    found = await preflight.check_database(async_sessionmaker(engine), MIGRATIONS)
    await engine.dispose()
    assert "row-level security" in by_status(found, "fail")


def _site(*, healthy: bool) -> httpx.AsyncClient:
    """The public site and API, set up well or badly."""

    def answer(request: httpx.Request) -> httpx.Response:
        path, origin = request.url.path, request.headers.get("origin", "")
        if request.url.scheme == "http" and healthy:
            return httpx.Response(308, headers={"location": "https://web/ar"})
        if path == "/robots.txt":
            return httpx.Response(200, text="Disallow: /ar/learn" if healthy else "Disallow: /")
        if path in ("/docs", "/openapi.json", "/metrics"):
            return httpx.Response(404 if healthy else 200)
        storage = "https://bucket.example" if healthy else ""
        headers = {"content-security-policy": f"default-src 'self'; media-src blob: {storage}"}
        if healthy:
            headers["strict-transport-security"] = "max-age=1"
        if origin == "https://web" or not healthy:
            headers["access-control-allow-origin"] = origin
        return httpx.Response(200, headers=headers)

    return httpx.AsyncClient(transport=httpx.MockTransport(answer))


async def test_the_public_side() -> None:
    async with _site(healthy=True) as http:
        findings = await preflight.check_site(http, "web")
        findings += await preflight.check_api(http, "api", "web")
        assert not by_status(findings, "fail")
    async with _site(healthy=False) as http:
        findings = await preflight.check_site(http, "web")
        findings += await preflight.check_api(http, "api", "web")
    problems = by_status(findings, "fail")
    for word in ("https", "HSTS", "STORAGE_ORIGIN", "search", "/docs", "/metrics", "example.org"):
        assert word in problems
