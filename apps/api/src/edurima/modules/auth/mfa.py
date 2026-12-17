"""Second-factor primitives (#149): TOTP codes, recovery codes, secret encryption, QR.

- TOTP follows RFC 6238 (HMAC-SHA1, 30-second steps, 6 digits), which every
  authenticator app supports. A code is accepted one step early or late (clock
  drift), and the step it matched is returned so the caller can refuse to
  accept the same code twice.
- The shared secret is encrypted at rest with AES-256-GCM. The user's id is the
  associated data, so a ciphertext copied onto another account won't decrypt.
- Recovery codes are random (80 bits), shown once, and stored only as SHA-256.

Pure functions only: no database and no HTTP, so they're easy to test.
"""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode
from uuid import UUID

import segno
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

STEP_SECONDS = 30
DIGITS = 6
# Steps accepted on each side of "now", for phones whose clock is a little off.
DRIFT_STEPS = 1
RECOVERY_CODE_COUNT = 10
# Version prefix of stored ciphertexts, so the scheme can change later.
_CIPHER_VERSION = "v1"
_ISSUER = "Edurima"
# Letters and digits that can't be confused when typed (no 0/O, 1/I/L).
_RECOVERY_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


# --- TOTP --------------------------------------------------------------------
def new_secret() -> str:
    """A new 160-bit TOTP secret, base32 without padding (what apps expect)."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _code_at(secret: str, step: int) -> str:
    """The code for one time step (RFC 4226 dynamic truncation)."""
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10**DIGITS).zfill(DIGITS)


def current_step(now: float | None = None) -> int:
    """The time step number for ``now`` (seconds since the epoch)."""
    return int((time.time() if now is None else now) // STEP_SECONDS)


def code_for(secret: str, now: float | None = None) -> str:
    """The code an authenticator app shows at ``now`` (used by tests and tools)."""
    return _code_at(secret, current_step(now))


def match_step(
    secret: str, code: str, *, after_step: int | None, now: float | None = None
) -> int | None:
    """Return the step ``code`` belongs to, or None if it doesn't match.

    Steps at or before ``after_step`` (the last one used) are never accepted,
    so a code seen over someone's shoulder can't be replayed.
    """
    code = code.strip().replace(" ", "")
    if len(code) != DIGITS or not code.isdigit():
        return None
    now_step = current_step(now)
    # Check every step in the window, in constant time per step.
    for step in range(now_step - DRIFT_STEPS, now_step + DRIFT_STEPS + 1):
        if after_step is not None and step <= after_step:
            continue
        if hmac.compare_digest(_code_at(secret, step), code):
            return step
    return None


def otpauth_uri(secret: str, account: str) -> str:
    """The ``otpauth://`` link that authenticator apps read from the QR code."""
    label = quote(f"{_ISSUER}:{account}")
    query = urlencode(
        {"secret": secret, "issuer": _ISSUER, "digits": DIGITS, "period": STEP_SECONDS}
    )
    return f"otpauth://totp/{label}?{query}"


def qr_svg_data_uri(text: str) -> str:
    """A QR code for ``text`` as an SVG ``data:`` URI (shown with <img>)."""
    return str(segno.make(text, error="m").svg_data_uri(scale=6, border=2))


# --- Secret encryption -----------------------------------------------------------
def _key(encryption_key: str) -> bytes:
    """Decode the 32-byte key from its URL-safe base64 form."""
    key = base64.urlsafe_b64decode(encryption_key + "=" * (-len(encryption_key) % 4))
    if len(key) != 32:
        raise ValueError("MFA_ENCRYPTION_KEY must be 32 bytes, URL-safe base64")
    return key


def encrypt_secret(secret: str, *, user_id: UUID, encryption_key: str) -> str:
    """Encrypt a TOTP secret for storage, bound to ``user_id``."""
    nonce = secrets.token_bytes(12)
    sealed = AESGCM(_key(encryption_key)).encrypt(nonce, secret.encode(), user_id.bytes)
    return f"{_CIPHER_VERSION}:{base64.urlsafe_b64encode(nonce + sealed).decode()}"


def decrypt_secret(stored: str, *, user_id: UUID, encryption_key: str) -> str | None:
    """Decrypt a stored secret; None if it was tampered with or belongs to another user."""
    version, _, payload = stored.partition(":")
    if version != _CIPHER_VERSION:
        return None
    raw = base64.urlsafe_b64decode(payload)
    try:
        plain = AESGCM(_key(encryption_key)).decrypt(raw[:12], raw[12:], user_id.bytes)
    except InvalidTag:
        return None
    return plain.decode()


# --- Recovery codes -----------------------------------------------------------
def new_recovery_codes() -> list[str]:
    """Ten one-time recovery codes like ``K7QM-2XPA-9RTW-HF3N`` (80 bits each)."""
    codes = []
    for _ in range(RECOVERY_CODE_COUNT):
        chars = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(16))
        codes.append("-".join(chars[i : i + 4] for i in range(0, 16, 4)))
    return codes


def normalise_recovery_code(code: str) -> str:
    """Upper-case and strip spaces and dashes, so typing style doesn't matter."""
    return "".join(c for c in code.upper() if c.isalnum())


def hash_recovery_code(code: str) -> str:
    """The stored form of a recovery code (hex SHA-256 of its normalised text)."""
    return hashlib.sha256(normalise_recovery_code(code).encode()).hexdigest()


def looks_like_recovery_code(code: str) -> bool:
    """True for input shaped like a recovery code rather than a 6-digit TOTP."""
    return len(normalise_recovery_code(code)) == 16
