"""Request IDs, problem+json errors, health endpoints and metrics."""

import socket
import urllib.request

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from edurima.core.config import Settings
from edurima.core.errors import NotFoundError
from edurima.main import create_app
from tests.conftest import requires_db


def _app_with_test_routes(settings: Settings) -> FastAPI:
    """Build the real app plus a few routes that trigger each error type."""
    app = create_app(settings)

    class Payload(BaseModel):
        name: str

    @app.get("/test/not-found")
    async def not_found() -> None:
        raise NotFoundError("Cohort not found.")

    @app.post("/test/validate")
    async def validate(payload: Payload) -> Payload:
        return payload

    @app.get("/test/boom")
    async def boom() -> None:
        raise RuntimeError("secret internal detail")

    return app


def test_request_id_is_generated_and_returned(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/healthz")
    # A request ID is always present in the response.
    assert len(response.headers["x-request-id"]) >= 8


def test_valid_incoming_request_id_is_reused(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/healthz", headers={"X-Request-ID": "edge-abc12345"})
    assert response.headers["x-request-id"] == "edge-abc12345"


def test_unsafe_incoming_request_id_is_replaced(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/healthz", headers={"X-Request-ID": "<script>"})
    assert response.headers["x-request-id"] != "<script>"


def test_app_error_becomes_problem_json(settings: Settings) -> None:
    with TestClient(_app_with_test_routes(settings)) as client:
        response = client.get("/test/not-found")
    # Status, content type and body follow RFC 7807, with our code and request ID.
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert body["code"] == "not_found"
    assert body["detail"] == "Cohort not found."
    assert body["request_id"] == response.headers["x-request-id"]


def test_validation_error_lists_fields(settings: Settings) -> None:
    with TestClient(_app_with_test_routes(settings)) as client:
        response = client.post("/test/validate", json={})
    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == "body.name"


def test_unexpected_error_hides_internals(settings: Settings) -> None:
    app = _app_with_test_routes(settings)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/test/boom")
    # The client gets a generic 500; the internal message never leaks.
    assert response.status_code == 500
    assert "secret" not in response.text


def test_unknown_route_uses_problem_json(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"


def test_liveness_never_depends_on_the_database() -> None:
    # Point at a port where nothing listens: liveness must still be OK.
    broken = Settings(edurima_env="test", database_url="postgresql+asyncpg://x:y@127.0.0.1:1/x")
    with TestClient(create_app(broken)) as client:
        assert client.get("/healthz").status_code == 200
        # ...while readiness correctly reports the database as unavailable.
        ready = client.get("/readyz")
    assert ready.status_code == 503
    assert ready.json()["checks"]["database"] == "unavailable"


@requires_db
def test_readiness_ok_with_database(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/readyz")
    assert response.status_code == 200


def test_valkey_outage_does_not_fail_readiness() -> None:
    # #297: with Valkey down, readiness reports the cache as degraded but is
    # decided by the database alone (here also unreachable, so 503 for that).
    broken = Settings(
        edurima_env="test",
        database_url="postgresql+asyncpg://x:y@127.0.0.1:1/x",
        redis_url="redis://127.0.0.1:1/0",
    )
    with TestClient(create_app(broken)) as client:
        ready = client.get("/readyz").json()
    assert ready["checks"] == {"database": "unavailable", "cache": "degraded"}


@requires_db
def test_readiness_ok_when_only_valkey_is_down(settings: Settings) -> None:
    down = settings.model_copy(update={"redis_url": "redis://127.0.0.1:1/0"})
    with TestClient(create_app(down)) as client:
        response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json()["checks"]["cache"] == "degraded"


def test_metrics_use_route_templates(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        client.get("/healthz")
        metrics = client.get("/metrics").text
    # Requests are counted per route template, keeping label cardinality bounded.
    assert 'http_requests_total{method="GET",route="/healthz",status="200"}' in metrics


def test_metrics_port_moves_metrics_off_the_public_listener(settings: Settings) -> None:
    # With METRICS_PORT set, the public app has no /metrics and the internal
    # listener serves it instead (#116).
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    internal = settings.model_copy(update={"metrics_port": port})
    with TestClient(create_app(internal)) as client:
        client.get("/healthz")
        assert client.get("/metrics").status_code == 404
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=5) as resp:
            body = resp.read().decode()
    assert "http_requests_total" in body


def test_cors_allows_only_the_web_origin(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        allowed = client.options(
            "/auth/login",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "X-CSRF-Token",
            },
        )
        denied = client.options(
            "/auth/login",
            headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
        )
    # The web app may send credentials and the CSRF header; other sites get no CORS grant.
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert allowed.headers["access-control-allow-credentials"] == "true"
    assert "access-control-allow-origin" not in denied.headers
