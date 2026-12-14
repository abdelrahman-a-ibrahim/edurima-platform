"""The API and the worker each load every model on startup (regression test).

Runs in a fresh Python process, like production, where only the modules that
the entry point imports are loaded. Without loading all models, SQLAlchemy can't
resolve cross-module foreign keys (e.g. outbox_events -> tenants) and the
worker crashed on its first query.
"""

import subprocess
import sys

import pytest

SNIPPETS = {
    "worker": "from edurima.worker import bootstrap; bootstrap()",
    "api": "from edurima.main import create_app; create_app()",
}


@pytest.mark.parametrize("name", SNIPPETS)
def test_entry_point_configures_all_mappers(name: str) -> None:
    code = SNIPPETS[name] + "; from sqlalchemy.orm import configure_mappers; configure_mappers()"
    result = subprocess.run(  # noqa: S603 (fixed interpreter and code)
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr[-2000:]
