"""Smoke test: the app starts and the root endpoint answers."""

from fastapi.testclient import TestClient

from edurima.core.config import Settings
from edurima.main import create_app


def test_root_returns_ok(settings: Settings) -> None:
    # Build a fresh app instance and call the root endpoint in-process.
    with TestClient(create_app(settings)) as client:
        response = client.get("/")

    # The service reports itself as healthy with its name and version.
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "edurima-api"
    assert body["status"] == "ok"
