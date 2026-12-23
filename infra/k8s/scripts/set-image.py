#!/usr/bin/env python3
"""Pin the image of one values file to a commit SHA and its digest (#62).

CD calls this instead of a YAML library so the file keeps its comments and
layout, and the bot commit diff shows only the two changed lines.

    set-image.py <values.yaml> <commit-sha> <sha256:digest>

It edits the top-level ``image:`` block only: ``tag:`` becomes the SHA and
``digest:`` is set (added under ``tag:`` when missing). It prints "changed"
or "unchanged" and exits non-zero on bad input or an unexpected file.
"""

import re
import sys
from pathlib import Path

# Inputs are checked strictly: a bad value here would deploy a wrong image.
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


def pin(text: str, sha: str, digest: str) -> str:
    """Return ``text`` with the image block pinned to ``sha`` and ``digest``."""
    lines = text.splitlines(keepends=True)

    # Locate the top-level "image:" key and the indented lines under it.
    try:
        start = next(i for i, line in enumerate(lines) if line.rstrip() == "image:")
    except StopIteration:
        raise ValueError("no top-level 'image:' block") from None
    end = start + 1
    while end < len(lines) and (lines[end].startswith((" ", "#")) or not lines[end].strip()):
        end += 1
    block = lines[start + 1 : end]

    # Replace the tag; it must exist so we know the indentation.
    tag_idx = next((i for i, line in enumerate(block) if re.match(r"^\s+tag:", line)), None)
    if tag_idx is None:
        raise ValueError("'image:' block has no 'tag:'")
    indent = re.match(r"^(\s+)", block[tag_idx]).group(1)
    block[tag_idx] = f"{indent}tag: {sha}\n"

    # Replace the digest, or add it right after the tag.
    dig_idx = next((i for i, line in enumerate(block) if re.match(r"^\s+digest:", line)), None)
    if dig_idx is None:
        block.insert(tag_idx + 1, f"{indent}digest: {digest}\n")
    else:
        block[dig_idx] = f"{indent}digest: {digest}\n"

    return "".join(lines[: start + 1] + block + lines[end:])


def main() -> int:
    """Command-line entry point."""
    if len(sys.argv) != 4:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    path, sha, digest = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    if not SHA_RE.match(sha):
        print(f"not a full commit SHA: {sha!r}", file=sys.stderr)
        return 2
    if not DIGEST_RE.match(digest):
        print(f"not a sha256 digest: {digest!r}", file=sys.stderr)
        return 2

    # Write only when something changes, so reruns make no empty commits.
    old = path.read_text()
    try:
        new = pin(old, sha, digest)
    except ValueError as err:
        print(f"{path}: {err}", file=sys.stderr)
        return 1
    if new == old:
        print("unchanged")
        return 0
    path.write_text(new)
    print("changed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
