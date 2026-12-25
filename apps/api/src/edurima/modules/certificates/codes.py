"""The code printed on a certificate: easy to read out, impossible to guess."""

import secrets

# Crockford's base 32: no I, L, O or U, so nothing looks like something else.
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
LENGTH = 16
_MISREAD = str.maketrans({"O": "0", "I": "1", "L": "1", "-": "", " ": ""})


def new_code() -> str:
    """80 random bits."""
    return "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))


def show(code: str) -> str:
    """In groups of four, as it is printed: "7K2M-…"."""
    return "-".join(code[i : i + 4] for i in range(0, len(code), 4))


def clean(typed: str) -> str | None:
    """The stored form of what somebody typed; None when it can't be a code."""
    code = typed.upper().translate(_MISREAD)
    return code if len(code) == LENGTH and set(code) <= set(ALPHABET) else None
