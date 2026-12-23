"""Key-value store port, its adapters, a resilient wrapper and a fixed-window rate limiter."""

import logging
import time
from dataclasses import dataclass
from typing import Protocol

from redis.asyncio import Redis

from edurima.core.config import Settings
from edurima.core.observability import CACHE_ERRORS

log = logging.getLogger(__name__)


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


class ResilientStore:
    """Wrap a shared store so its outage degrades the API instead of breaking it (#297).

    Valkey only holds caches and rate-limit counters, so losing it must never
    fail a request. On any error from the primary store:

    - ``get`` is a cache miss and ``set``/``delete`` are skipped;
    - ``incr_with_ttl`` counts in a per-process memory store, so rate limits
      still hold per replica (looser across replicas, never off).

    Each failure increments ``edurima_cache_errors_total``; a warning is logged
    at most once per ``log_every_seconds`` so an outage doesn't flood the logs.
    """

    def __init__(self, primary: KeyValueStore, log_every_seconds: float = 60.0) -> None:
        """Use ``primary`` while it works, and a private memory store as the fallback."""
        self.primary = primary
        self.fallback = MemoryStore()
        self._log_every = log_every_seconds
        self._last_log = float("-inf")

    def _failed(self, operation: str, exc: Exception) -> None:
        """Count a failed call and log it, throttled."""
        CACHE_ERRORS.labels(operation=operation).inc()
        now = time.monotonic()
        if now - self._last_log >= self._log_every:
            self._last_log = now
            log.warning(
                "key-value store unavailable, using fallback: %s: %s", operation, type(exc).__name__
            )

    async def get(self, key: str) -> str | None:
        """Return the value at ``key``; a store error is a cache miss."""
        try:
            return await self.primary.get(key)
        except Exception as exc:  # noqa: BLE001 (any store failure degrades, never raises)
            self._failed("get", exc)
            return None

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        """Store ``value``; skipped when the store is down."""
        try:
            await self.primary.set(key, value, ttl_seconds)
        except Exception as exc:  # noqa: BLE001
            self._failed("set", exc)

    async def delete(self, key: str) -> None:
        """Remove ``key``; skipped when the store is down (entries expire anyway)."""
        try:
            await self.primary.delete(key)
        except Exception as exc:  # noqa: BLE001
            self._failed("delete", exc)

    async def incr_with_ttl(self, key: str, ttl_seconds: int) -> int:
        """Increment in the shared store, or in the per-process fallback when it is down."""
        try:
            return await self.primary.incr_with_ttl(key, ttl_seconds)
        except Exception as exc:  # noqa: BLE001
            self._failed("incr", exc)
            return await self.fallback.incr_with_ttl(key, ttl_seconds)

    async def ping(self) -> bool:
        """Report the primary store's real state (used by health reporting)."""
        try:
            return await self.primary.ping()
        except Exception:  # noqa: BLE001
            return False

    async def close(self) -> None:
        """Close the primary store's connections when it has any."""
        close = getattr(self.primary, "close", None)
        if close is not None:
            await close()


def create_store(settings: Settings) -> KeyValueStore:
    """Return Valkey wrapped in ``ResilientStore`` when ``REDIS_URL`` is set, else memory."""
    if settings.redis_url:
        return ResilientStore(ValkeyStore(settings.redis_url))
    return MemoryStore()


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
