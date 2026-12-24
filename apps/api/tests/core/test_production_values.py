"""Every production process must start with the values we deploy and all secrets set.

The api, the worker and the transcoder share the settings class and one Secret, but
each has its own values file. A setting that production insists on and only the api
had would stop the worker from starting, so every optional key is present here too.
"""

import re
from pathlib import Path

import pytest

from edurima.core.config import Settings

VALUES = Path(__file__).parents[4] / "infra" / "k8s" / "values" / "prod"

# What the sealed Secret "edurima-api" holds once everything is switched on.
SECRETS = {
    "JWT_SECRET": "j" * 40,
    "MFA_ENCRYPTION_KEY": "m" * 43,
    "JITSI_APP_SECRET": "a" * 40,
    "JITSI_WEBHOOK_SECRET": "w" * 40,
    "S3_SECRET_ACCESS_KEY": "s" * 40,
    "GOOGLE_CLIENT_ID": "id",
    "GOOGLE_CLIENT_SECRET": "dummy",
    "PAYMOB_SECRET_KEY": "sk_live_dummy",
    "PAYMOB_PUBLIC_KEY": "pk_live_dummy",
    "PAYMOB_HMAC_SECRET": "dummy",
    "PAYMOB_API_KEY": "dummy",
    "PAYMOB_INTEGRATION_IDS": "[1]",
}


def _env(component: str) -> dict[str, str]:
    """The plain ``env:`` block of a values file (flat ``KEY: value`` lines)."""
    text = (VALUES / f"{component}.yaml").read_text()
    block = re.search(r"^env:\n((?:(?:  .*)?\n)+)", text, re.MULTILINE)
    assert block, component
    pairs = re.findall(r"^  ([A-Z0-9_]+): (.+)$", block[1], re.MULTILINE)
    return {key: value.strip("\"'") for key, value in pairs}


@pytest.mark.skipif(not VALUES.exists(), reason="only in the full repository")
@pytest.mark.parametrize("component", ["api", "worker", "transcoder"])
def test_production_settings_are_complete(component: str, monkeypatch: pytest.MonkeyPatch) -> None:
    for key, value in {**_env(component), **SECRETS}.items():
        monkeypatch.setenv(key, value)
    settings = Settings()
    assert settings.is_production and settings.google_enabled and settings.paymob_enabled
