"""Origin allow-list, security headers and production-only hardening (#121)."""

import pytest
from fastapi.testclient import TestClient

from edurima.core.config import Settings
from edurima.main import create_app

ALLOWED = "http://localhost:3000"


def test_unknown_origin_is_rejected(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.post("/auth/login", headers={"Origin": "https://evil.example"}, json={})
    # Refused before any handler runs, as problem+json with our code.
    assert response.status_code == 403
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "origin_not_allowed"
    # Even the refusal carries a request ID and the security headers.
    assert response.headers["x-request-id"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_null_origin_is_rejected(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/", headers={"Origin": "null"})
    assert response.status_code == 403


def test_allowed_origin_and_no_origin_pass(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        allowed = client.get("/", headers={"Origin": ALLOWED})
        server_side = client.get("/")
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == ALLOWED
    assert allowed.headers["access-control-allow-credentials"] == "true"
    assert server_side.status_code == 200


def test_preflight_from_unknown_origin_gets_no_cors_grant(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.options(
            "/auth/login",
            headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
        )
    # The browser never gets permission to send the real request.
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_security_headers_on_api_responses(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/")
    headers = response.headers
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["cross-origin-opener-policy"] == "same-origin"
    assert headers["cross-origin-resource-policy"] == "same-site"
    assert "default-src 'none'" in headers["content-security-policy"]
    assert headers["cache-control"] == "no-store"
    # HSTS follows COOKIE_SECURE (true by default, meaning HTTPS).
    assert headers["strict-transport-security"].startswith("max-age=63072000")


def test_no_hsts_without_https(settings: Settings) -> None:
    local = settings.model_copy(update={"cookie_secure": False})
    with TestClient(create_app(local)) as client:
        response = client.get("/")
    assert "strict-transport-security" not in response.headers


def test_docs_have_no_strict_csp_outside_production(settings: Settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/docs")
    assert response.status_code == 200
    assert "content-security-policy" not in response.headers


def _prod(**overrides: object) -> Settings:
    """Production settings that pass every other startup check."""
    values: dict[str, object] = {
        "edurima_env": "prod",
        "redis_url": "redis://valkey:6379/0",
        "jwt_secret": "x" * 48,
        "jitsi_app_secret": "y" * 48,
        "jitsi_webhook_secret": "w" * 48,
        "s3_secret_access_key": "z" * 40,
        "antivirus_backend": "clamd",
        "mfa_encryption_key": "a" * 43,
        "cors_origins": ["https://www.edurima.com"],
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_production_hides_docs_and_schema() -> None:
    with TestClient(create_app(_prod())) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404


@pytest.mark.parametrize("origins", [["*"], ["http://www.edurima.com"]])
def test_production_refuses_loose_cors(origins: list[str]) -> None:
    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        _prod(cors_origins=origins)


def test_production_refuses_the_development_mfa_key() -> None:
    # TOTP secrets encrypted with a key in the repository would not be secret (#149).
    with pytest.raises(ValueError, match="MFA_ENCRYPTION_KEY"):
        _prod(mfa_encryption_key=Settings().mfa_encryption_key.get_secret_value())


def test_production_refuses_dev_jitsi_webhook_secret() -> None:
    # A known token would let anyone write attendance (#176).
    with pytest.raises(ValueError, match="JITSI_WEBHOOK_SECRET"):
        _prod(jitsi_webhook_secret=Settings().jitsi_webhook_secret.get_secret_value())


def test_staging_refuses_the_production_jitsi_identity() -> None:
    """Staging tokens must never carry the issuer production Jitsi accepts (#301)."""
    with pytest.raises(ValueError, match="JITSI_APP_ID"):
        Settings(edurima_env="staging", jitsi_app_id="edurima")
    assert Settings(edurima_env="staging", jitsi_app_id="edurima-staging").jitsi_app_id
