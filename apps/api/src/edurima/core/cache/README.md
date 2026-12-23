# `core.cache`: key-value store and rate limiting

## Purpose
Fast shared state for caching and **distributed** rate limiting (limits that hold across every API replica).

## Features
- `KeyValueStore` port: `get`, `set` (with TTL), `delete`, `incr_with_ttl`, `ping`.
- Adapters: `ValkeyStore` (Valkey/Redis, also works with ElastiCache) and `MemoryStore` (tests and single-process local runs).
- `ResilientStore` wraps Valkey in every environment that sets `REDIS_URL` (#297). When Valkey fails, reads are cache misses, writes are skipped and rate-limit counters move to a per-process memory store, so limits still hold per replica. Failures increment `edurima_cache_errors_total{operation}` and log a warning at most once a minute.
- `RateLimiter.hit(key, limit=, window_seconds=)`: fixed-window limiter returning `allowed`, `remaining`, `retry_after_seconds`.
- Production refuses to start without `REDIS_URL`, since per-process limits would be bypassable.

## Public interface
```python
store = request.app.state.store  # created at startup by create_store(settings)
limiter = RateLimiter(store)
result = await limiter.hit(f"login:ip:{ip}", limit=5, window_seconds=60)
```

## Connections
- Used by: auth (login, sign-up and reset rate limits, #81), catalog (cached public pages, #92).
- Depends on: Valkey via `REDIS_URL`. `/readyz` reports it as `cache: ok` or `cache: degraded`, but readiness depends on the database only: one Valkey restart must not take every api pod out of service.

## Data
No database tables. Keys are namespaced (`rl:...` for rate limits).

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `REDIS_URL` | unset | Valkey/Redis URL; required in production |

## How to test
`uv run pytest tests/core/test_cache.py` (Valkey tests run when `REDIS_URL` is set).
