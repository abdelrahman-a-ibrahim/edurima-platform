"""Key-value store adapters and the rate limiter (#139)."""

import os

import pytest

from edurima.core.cache.port import MemoryStore, RateLimiter, ResilientStore, ValkeyStore
from edurima.core.config import Settings

REDIS_URL = os.environ.get("REDIS_URL")


@pytest.fixture(params=["memory", "valkey"])
async def store(request: pytest.FixtureRequest):  # type: ignore[no-untyped-def]
    """Run every test against both adapters (Valkey only when REDIS_URL is set)."""
    if request.param == "memory":
        yield MemoryStore()
        return
    if not REDIS_URL:
        pytest.skip("REDIS_URL not set")
    s = ValkeyStore(REDIS_URL)
    if not await s.ping():
        pytest.skip("Valkey not reachable")
    yield s
    await s.close()


async def test_set_get_delete(store) -> None:  # type: ignore[no-untyped-def]
    await store.set("test:key", "value", ttl_seconds=60)
    assert await store.get("test:key") == "value"
    await store.delete("test:key")
    assert await store.get("test:key") is None


async def test_rate_limiter_blocks_after_limit(store) -> None:  # type: ignore[no-untyped-def]
    limiter = RateLimiter(store, prefix="rl-test")
    key = f"login:{id(store)}"
    # Five attempts are allowed, the sixth in the same window is refused.
    results = [await limiter.hit(key, limit=5, window_seconds=60) for _ in range(6)]
    assert [r.allowed for r in results] == [True] * 5 + [False]
    assert results[-1].retry_after_seconds > 0
    assert results[0].remaining == 4


async def test_memory_store_expires_values(monkeypatch: pytest.MonkeyPatch) -> None:
    store = MemoryStore()
    now = [1000.0]
    monkeypatch.setattr("edurima.core.cache.port.time.monotonic", lambda: now[0])
    await store.set("k", "v", ttl_seconds=10)
    now[0] += 11
    assert await store.get("k") is None


def test_production_requires_shared_store() -> None:
    # Per-process rate limits in production would be bypassable: refuse to start.
    with pytest.raises(ValueError, match="REDIS_URL"):
        Settings(edurima_env="prod", redis_url=None)


class _DownStore(MemoryStore):
    """A store whose every call fails, like Valkey during a restart."""

    async def get(self, key: str) -> str | None:
        raise ConnectionError("down")

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        raise ConnectionError("down")

    async def delete(self, key: str) -> None:
        raise ConnectionError("down")

    async def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        raise ConnectionError("down")

    async def ping(self) -> bool:
        raise ConnectionError("down")


async def test_resilient_store_degrades_instead_of_raising() -> None:
    # #297: a Valkey outage is a cache miss, never an exception in the request.
    store = ResilientStore(_DownStore())
    await store.set("k", "v", ttl_seconds=60)
    await store.delete("k")
    assert await store.get("k") is None
    assert await store.ping() is False


async def test_rate_limits_still_hold_when_the_store_is_down() -> None:
    # Counters fall back to the process, so a login limit stays enforced.
    limiter = RateLimiter(ResilientStore(_DownStore()))
    results = [await limiter.hit("login:x", limit=3, window_seconds=60) for _ in range(4)]
    assert [r.allowed for r in results] == [True, True, True, False]


async def test_resilient_store_uses_the_primary_when_it_works() -> None:
    primary = MemoryStore()
    store = ResilientStore(primary)
    await store.set("k", "v", ttl_seconds=60)
    assert await primary.get("k") == "v"
    assert await store.incr_with_ttl("n", 60) == 1
    assert await primary.get("n") == "1"


def test_unreachable_valkey_url_is_wrapped() -> None:
    from edurima.core.cache.port import create_store

    store = create_store(Settings(edurima_env="test", redis_url="redis://127.0.0.1:1/0"))
    assert isinstance(store, ResilientStore)
