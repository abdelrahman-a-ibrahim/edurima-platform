"""argon2id password hashing."""

from edurima.modules.auth.passwords import hash_password, needs_rehash, verify_password


def test_hash_and_verify() -> None:
    hashed = hash_password("correct horse battery staple")
    # Hashes are argon2id, salted (never equal to the password) and verifiable.
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "correct horse battery staple")
    assert not verify_password(hashed, "wrong password")
    assert not needs_rehash(hashed)


def test_same_password_gives_different_hashes() -> None:
    assert hash_password("same") != hash_password("same")


def test_garbage_hash_is_rejected_not_crashing() -> None:
    assert not verify_password("not-a-hash", "anything")
