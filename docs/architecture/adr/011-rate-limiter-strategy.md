# ADR-011: Rate Limiter Strategy

**Status**: Proposed
**Date**: 2026-02-14

## Context

The current rate limiter (`src/core/middleware/rate_limit.py`) uses an in-memory token bucket algorithm with a plain `dict[str, RateLimitBucket]`. This has two problems:

1. **Unbounded memory**: the `_buckets` dictionary grows without limit as new client IPs are seen. A slow leak under sustained traffic or a deliberate attack with rotating IPs can exhaust server memory.
2. **No multi-instance support**: in a multi-server deployment, each instance maintains its own bucket state. A client can multiply its effective rate limit by the number of instances.

## Decision

### Phase 1 (current scope): TTLCache

Replace the plain `dict` with a TTL-expiring cache (e.g., `cachetools.TTLCache` with `maxsize=10_000` and `ttl=120`). This bounds memory usage and automatically evicts stale entries.

```python
from cachetools import TTLCache

class InMemoryRateLimiter:
    def __init__(self, requests_per_minute: int, burst_size: int) -> None:
        self.rate = requests_per_minute / 60.0
        self.burst_size = burst_size
        self._buckets: TTLCache[str, RateLimitBucket] = TTLCache(
            maxsize=10_000, ttl=120,
        )
```

### Phase 2 (multi-instance): Redis sliding window

When scaling to multiple server instances, migrate to a Redis-backed sliding window rate limiter. Use `MULTI`/`EXEC` with sorted sets for atomic per-key counting:

```
ZADD rate:{ip} {now} {request_id}
ZREMRANGEBYSCORE rate:{ip} 0 {now - window}
ZCARD rate:{ip}
EXPIRE rate:{ip} {window}
```

Phase 2 should be implemented only when horizontal scaling is actually needed.

## Consequences

### Positive

- Bounded memory usage (max 10,000 entries)
- Automatic cleanup of inactive clients
- No behavioral change for legitimate users
- Clear migration path to Redis when needed

### Negative

- Phase 1 still has per-instance limitation (acceptable for single-server MVP)
- TTLCache eviction under extreme load may reset limits for some clients
- Phase 2 adds Redis as infrastructure dependency

## Alternatives Considered

### Alternative A: Periodic cleanup task

Run a background task every N seconds to purge expired buckets.

Why rejected: adds complexity (background task lifecycle, race conditions) for the same result. TTLCache is simpler and battle-tested.

### Alternative B: Redis from the start

Deploy Redis immediately and implement distributed rate limiting.

Why rejected: premature optimization. The project currently runs on a single server. Adding Redis increases infrastructure cost and operational complexity without current benefit.

### Alternative C: External rate limiting (nginx/Cloudflare)

Delegate rate limiting to a reverse proxy or CDN.

Why rejected: application-level rate limiting provides finer control (per-user, per-endpoint), and the health check exclusion logic is domain-specific. External rate limiting can be layered on top later.
