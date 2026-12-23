"""Tests for the first-connection wait of one-shot jobs (#309)."""

from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from edurima.core.db.wait import connect_with_retry


class _FakeEngine:
    """Engine whose ``connect`` raises the given errors in order, then succeeds."""

    def __init__(self, *errors: Exception) -> None:
        """Remember the errors to raise and count the calls."""
        self.errors = list(errors)
        self.calls = 0

    async def connect(self) -> Any:
        """Raise the next error, or return a stand-in connection."""
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return "connection"


async def test_refused_connection_is_retried() -> None:
    """Two refused attempts, then the connection opens."""
    engine = _FakeEngine(ConnectionRefusedError(), ConnectionRefusedError())
    result = await connect_with_retry(cast(AsyncEngine, engine), delay_seconds=0)
    assert result == "connection"
    assert engine.calls == 3


async def test_other_errors_are_not_retried() -> None:
    """An error that is not about the network fails at once."""
    engine = _FakeEngine(ValueError("bad password"))
    with pytest.raises(ValueError, match="bad password"):
        await connect_with_retry(cast(AsyncEngine, engine), delay_seconds=0)
    assert engine.calls == 1


async def test_gives_up_after_the_limit() -> None:
    """Past the time limit the original network error is raised."""
    engine = _FakeEngine(ConnectionRefusedError())
    with pytest.raises(ConnectionRefusedError):
        await connect_with_retry(cast(AsyncEngine, engine), timeout_seconds=0, delay_seconds=1)
    assert engine.calls == 1
