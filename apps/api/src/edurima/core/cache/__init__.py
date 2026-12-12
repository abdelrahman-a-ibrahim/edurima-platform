"""Cache and distributed rate limiting behind one small port.

Code depends on ``KeyValueStore`` and ``RateLimiter`` only. ``create_store``
picks the adapter from settings: Valkey/Redis when ``REDIS_URL`` is set (shared
by all replicas; swappable for ElastiCache by changing the URL), otherwise an
in-memory store for tests and local runs. See ``README.md`` in this folder.
"""

from edurima.core.cache.port import KeyValueStore, RateLimiter, RateLimitResult, create_store

__all__ = ["KeyValueStore", "RateLimitResult", "RateLimiter", "create_store"]
