"""The committed openapi.json matches the code (the web client is generated from it)."""

import subprocess
import sys
from pathlib import Path


def test_openapi_json_is_up_to_date() -> None:
    script = Path(__file__).resolve().parent.parent / "scripts" / "export_openapi.py"
    result = subprocess.run(  # noqa: S603 (fixed, trusted script path)
        [sys.executable, str(script), "--check"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
