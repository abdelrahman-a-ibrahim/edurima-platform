"""Breached-password check against Have I Been Pwned (#150).

Uses the k-anonymity range API: only the first 5 characters of the password's
SHA-1 hash leave our servers, never the password or its full hash. If HIBP is
unreachable we fail open (allow the password) and log it, so an outage of a
third party can't block sign-ups.
"""

import hashlib

import httpx

from edurima.core.logging import get_logger

log = get_logger(__name__)

HIBP_RANGE_URL = "https://api.pwnedpasswords.com/range/{prefix}"


async def is_breached(password: str, *, timeout: float = 2.0) -> bool:
    """Return True if ``password`` appears in known data breaches."""
    # SHA-1 is what the HIBP API uses; it is NOT used for storing passwords.
    # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1
    digest = hashlib.sha1(password.encode(), usedforsecurity=False).hexdigest().upper()
    prefix, suffix = digest[:5], digest[5:]
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            # "Add-Padding" makes all responses similar in size (more privacy).
            response = await client.get(
                HIBP_RANGE_URL.format(prefix=prefix), headers={"Add-Padding": "true"}
            )
            response.raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("hibp_unavailable", error=str(exc))
        return False
    # Each line is "SUFFIX:COUNT"; padded entries have count 0.
    for line in response.text.splitlines():
        candidate, _, count = line.partition(":")
        if candidate == suffix and count.strip() != "0":
            return True
    return False
