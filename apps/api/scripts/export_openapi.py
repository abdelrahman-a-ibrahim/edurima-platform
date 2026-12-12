"""Write the API's OpenAPI schema to ``apps/api/openapi.json``.

The web app generates its typed client from this file (#86). CI runs this
script with ``--check`` and fails if the committed file is out of date, so the
API and the web client can never silently drift apart (#71).

Usage:
    uv run python scripts/export_openapi.py          # write the file
    uv run python scripts/export_openapi.py --check  # verify it is current
"""

import json
import sys
from pathlib import Path

from edurima.main import create_app

OUTPUT = Path(__file__).resolve().parent.parent / "openapi.json"


def main() -> int:
    """Export (or check) the schema; return the process exit code."""
    # Render the schema deterministically (sorted keys, stable indentation).
    schema = json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n"

    # --check: compare with the committed file instead of writing it.
    if "--check" in sys.argv:
        if not OUTPUT.exists() or OUTPUT.read_text() != schema:
            print("openapi.json is out of date: run scripts/export_openapi.py", file=sys.stderr)
            return 1
        print("openapi.json is up to date")
        return 0

    OUTPUT.write_text(schema)
    print(f"wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
