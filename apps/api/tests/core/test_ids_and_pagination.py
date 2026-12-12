"""UUIDv7 ids and cursor pagination helpers."""

import pytest

from edurima.core.errors import BadRequestError
from edurima.core.ids import new_id
from edurima.core.pagination import decode_cursor, encode_cursor


def test_new_id_is_uuid7_and_time_ordered() -> None:
    # Generate ids in sequence: each must be version 7 and sort after the previous one.
    ids = [new_id() for _ in range(50)]
    assert all(i.version == 7 for i in ids)
    assert ids == sorted(ids)


def test_cursor_round_trip() -> None:
    # Encoding then decoding returns the same id, and the cursor is URL-safe.
    some_id = new_id()
    cursor = encode_cursor(some_id)
    assert decode_cursor(cursor) == some_id
    assert "=" not in cursor and "/" not in cursor and "+" not in cursor


@pytest.mark.parametrize("bad", ["", "not-a-cursor!", "AAAA"])
def test_invalid_cursor_is_a_bad_request(bad: str) -> None:
    # Clients must never be able to cause a 500 with a hand-crafted cursor.
    with pytest.raises(BadRequestError):
        decode_cursor(bad)
