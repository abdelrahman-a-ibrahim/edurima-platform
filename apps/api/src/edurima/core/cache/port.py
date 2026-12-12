"""Key-value store port, its two adapters, and a fixed-window rate limiter."""

import time
from dataclasses import dataclass
from typing import Protocol

from redis.asyncio import Redis

from edurima.core.config import Settings


class KeyValueStore(Protocol):
    """Minimal async key-value operations used by cache and rate limiting."""

    async def get(self, key: str) -> str | None:
        """Return the value at ``key`` or None."""
        ...

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        """Store ``value`` at ``key`` for ``ttl_seconds``."""
        ...

    async def delete(self, key: str) -> None:
        """Remove ``key`` (no error if missing)."""
        ...

    async def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        """Atomically increment ``key`` (creating it with ``ttl_seconds``); return the new value."""
        ...

    async def ping(self) -> bool:
        """Return True if the store is reachable."""
        ...


class MemoryStore:
    """In-process store for tests and single-process local runs (not shared!)."""

    def __init__(self) -> None:
        """Start empty. Values are (value, expires_at_monotonic)."""
        self._data: dict[str, tuple[str, float]] = {}

    def _alive(self, key: str) -> tuple[str, float] | None:
        """Return the entry if present and not expired (expired entries are dropped)."""
        entry = self._data.get(key)
        if entry and entry[1] <= time.monotonic():
            del self._data[key]
            return None
        return entry

    async def get(self, key: str) -> str | None:
        """Return the value at ``key`` or None."""
        entry = self._alive(key)
        return entry[0] if entry else None

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        """Store ``value`` for ``ttl_seconds``."""
        self._data[key] = (value, time.monotonic() + ttl_seconds)

    async def delete(self, key: str) -> None:
        """Remove ``key``."""
        self._data.pop(key, None)

    async def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        """Increment a counter, keeping the original expiry of its window."""
        entry = self._alive(key)
        value = int(entry[0]) + 1 if entry else 1
        expires = entry[1] if entry else time.monotonic() + ttl_seconds
        self._data[key] = (str(value), expires)
        return value

    async def ping(self) -> bool:
        """Always reachable."""
        return True


class ValkeyStore:
    """Valkey/Redis adapter (shared across all API replicas)."""

    def __init__(self, url: str) -> None:
        """Create a pooled client for ``url`` (connections open lazily)."""
        self._redis: Redis = Redis.from_url(url, decode_responses=True)

    async def get(self, key: str) -> str | None:
        """Return the value at ``key`` or None."""
        value = await self._redis.get(key)
        # decode_responses=True means values are str; normalise defensively for typing.
        return value.decode() if isinstance(value, bytes) else value

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        """Store ``value`` with an expiry."""
        await self._redis.set(key, value, ex=ttl_seconds)

    async def delete(self, key: str) -> None:
        """Remove ``key``."""
        await self._redis.delete(key)

    async def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        """INCR and set the expiry only when the key is new, in one round trip."""
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, ttl_seconds, nx=True)
            value, _ = await pipe.execute()
        return int(value)

    async def ping(self) -> bool:
        """Return True if Valkey answers PING."""
        try:
            return bool(await self._redis.ping())
        except Exception:  # noqa: BLE001
            return False

    async def close(self) -> None:
        """Close pooled connections (application shutdown)."""
        await self._redis.aclose()


def create_store(settings: Settings) -> KeyValueStore:
    """Return the Valkey adapter when ``REDIS_URL`` is set, else the memory store."""
    return ValkeyStore(settings.redis_url) if settings.redis_url else MemoryStore()


@dataclass
class RateLimitResult:
    """Outcome of a rate-limit check."""

    allowed: bool
    remaining: int
    retry_after_seconds: int


class RateLimiter:
    """Fixed-window rate limiter on a shared store (works across replicas).

    Example: ``await limiter.hit("login:ip:1.2.3.4", limit=5, window_seconds=60)``
    allows 5 hits per IP per minute.
    """

    def __init__(self, store: KeyValueStore, prefix: str = "rl") -> None:
        """Use ``store`` for counters; keys are namespaced with ``prefix``."""
        self.store = store
        self.prefix = prefix

    async def hit(self, key: str, *, limit: int, window_seconds: int) -> RateLimitResult:
        """Count one hit for ``key`` in the current window and decide if it is allowed."""
        # Bucket keys by window number, so each window starts from zero.
        window = int(time.time() // window_seconds)
        count = await self.store.incr_with_ttl(f"{self.prefix}:{key}:{window}", window_seconds)
        retry_after = window_seconds - int(time.time() % window_seconds)
        return RateLimitResult(
            allowed=count <= limit,
            remaining=max(0, limit - count),
            retry_after_seconds=retry_after if count > limit else 0,
        )
