# Rate Limiting

The API uses a three-level sliding window rate limiter to protect against abuse and distribute capacity fairly. Read this page to understand how request budgets are enforced, how to handle 429 responses, and how to tune limits via configuration.

## Architecture: SlidingWindowCounter

```python
# src/core/middleware/rate_limit.py

class SlidingWindowCounter:
    """Sliding window log rate limiter using deque + TTLCache."""

    def __init__(self, max_keys: int, key_ttl: int) -> None:
        self._cache: TTLCache[str, deque[float]] = TTLCache(maxsize=max_keys, ttl=key_ttl)

    def check(self, key: str, limit: int, window_seconds: int) -> BucketCheckResult:
        now_mono = time.monotonic()
        cutoff = now_mono - window_seconds

        window = self._cache.get(key)
        if window is None:
            window = deque()
            self._cache[key] = window

        # Evict expired entries
        while window and window[0] <= cutoff:
            window.popleft()

        if len(window) < limit:
            window.append(now_mono)
            ...
```

Each key (IP, account, or endpoint) maps to a `deque` of timestamps. On every request the counter evicts entries older than the window, then checks if space remains. `TTLCache` from `cachetools` bounds memory by evicting stale keys automatically.

The counter is synchronous. It runs inside the async middleware but never awaits, so it does not block the event loop.

### Why not Redis?

The project runs on a single server today. An in-memory counter avoids an external dependency. When horizontal scaling arrives, the plan is to migrate to a Redis-backed sorted-set counter. See [ADR-011](../../../architecture/adr/011-rate-limiter-strategy.md) for the full decision record.

## Three Levels of Rate Limiting

Every request passes through up to three buckets, evaluated in order.

```
Request
  |
  v
[Level 1: IP bucket]  ──── 429 if exceeded
  |
  v
[Level 2: Account bucket]  ──── 429 if exceeded  (authenticated only)
  |
  v
[Level 3: Endpoint bucket]  ──── 429 if exceeded  (if a rule matches)
  |
  v
Application
```

### Level 1: IP

Applied to every request. The key is the client IP extracted from `X-Forwarded-For`, `X-Real-IP`, or the socket address.

```python
ip_result = self.counter.check(f"ip:{client_ip}", self.config.ip_limit, self.config.ip_window)
```

Default: **300 requests per 60 seconds**.

### Level 2: Account

Applied only when a valid JWT is present (cookie `access_token` or `Authorization: Bearer` header). The middleware decodes the token without a database call to extract the `sub` claim.

```python
account_key = f"account:{user_id}"
account_result = self.counter.check(account_key, self.config.account_limit, self.config.account_window)
```

Default: **200 requests per 60 seconds**.

An invalid or expired JWT is treated as anonymous. The request falls back to IP-only limiting.

### Level 3: Endpoint

Applied when the request method and path match a configured `EndpointRule`. The key includes the user ID and a bucket name, so limits are per-user.

```python
endpoint_key = f"endpoint:{user_id}:{rule.bucket_name}"
endpoint_result = self.counter.check(endpoint_key, rule.limit, rule.window_seconds)
```

Default endpoint rules:

| Methods | Path prefix | Bucket name | Limit | Window |
|---------|-------------|-------------|-------|--------|
| POST | `/v1/auth` | `post_auth` | 10 | 60s |
| POST | `/v1/battles` | `post_battles` | 20 | 60s |
| GET | `/v1/creatures` | `get_creatures` | 60 | 60s |
| GET | `/v1/` | `get_other` | 120 | 60s |
| POST, PUT, DELETE, PATCH | `/v1/` | `mutate_other` | 40 | 60s |

Rules are matched top-to-bottom. The first matching rule wins. Put specific prefixes before broad ones.

## Response Headers

Every successful response includes rate limit headers from the strictest bucket (lowest remaining-to-limit ratio).

| Header | Value | Example |
|--------|-------|---------|
| `X-RateLimit-Limit` | Maximum requests allowed in the window | `200` |
| `X-RateLimit-Remaining` | Requests left in the current window | `142` |
| `X-RateLimit-Reset` | Unix timestamp when the window resets | `1710500400` |

The middleware picks the strictest bucket using a remaining/limit ratio comparison:

```python
@staticmethod
def _strictest_result(
    first: BucketCheckResult,
    *rest: BucketCheckResult | None,
) -> BucketCheckResult:
    strictest = first
    strictest_ratio = first.remaining / first.limit if first.limit > 0 else 0.0
    for result in rest:
        if result is None:
            continue
        ratio = result.remaining / result.limit if result.limit > 0 else 0.0
        if ratio < strictest_ratio:
            strictest = result
            strictest_ratio = ratio
    return strictest
```

## 429 Response Format

When any bucket is exhausted, the middleware returns a `429 Too Many Requests` response immediately, before the request reaches the application.

```json
{
  "error": "rate_limited",
  "retry_after": 12,
  "bucket": "post_auth",
  "request_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
}
```

| Field | Type | Description |
|-------|------|-------------|
| `error` | string | Always `"rate_limited"` |
| `retry_after` | integer | Seconds to wait before retrying |
| `bucket` | string | Name of the exhausted bucket |
| `request_id` | string or null | Request ID from `RequestIDMiddleware` |

The response also includes four headers:

| Header | Value |
|--------|-------|
| `X-RateLimit-Limit` | Bucket capacity |
| `X-RateLimit-Remaining` | `0` |
| `X-RateLimit-Reset` | Unix timestamp when a slot opens |
| `Retry-After` | Seconds to wait (same as `retry_after` in body) |

## Configuration

All settings live in `RateLimitSettings` inside `src/config.py`. Environment variables use the `RATE_LIMIT__` prefix.

| Env variable | Type | Default | Description |
|-------------|------|---------|-------------|
| `RATE_LIMIT__ENABLED` | bool | `true` | Enable or disable the middleware entirely |
| `RATE_LIMIT__IP__LIMIT` | int | `300` | Max requests per IP per window |
| `RATE_LIMIT__IP__WINDOW_SECONDS` | int | `60` | IP bucket window in seconds |
| `RATE_LIMIT__ACCOUNT__LIMIT` | int | `200` | Max requests per account per window |
| `RATE_LIMIT__ACCOUNT__WINDOW_SECONDS` | int | `60` | Account bucket window in seconds |
| `RATE_LIMIT__CACHE_MAX_SIZE` | int | `50000` | Maximum number of keys in the TTLCache |
| `RATE_LIMIT__CACHE_TTL` | int | `120` | Time-to-live for inactive keys (seconds) |

Endpoint rules are configured as a list in `RateLimitSettings.endpoint_rules`. Override them via environment variables:

```bash
# Override the auth endpoint limit
RATE_LIMIT__ENDPOINT_RULES='[{"methods":["POST"],"path_prefix":"/v1/auth","bucket_name":"post_auth","limit":5,"window_seconds":60}]'
```

To disable rate limiting entirely (useful in tests):

```bash
RATE_LIMIT__ENABLED=false
```

## Excluded Paths

Health and metrics endpoints are excluded from rate limiting. They always pass through.

```python
# src/core/middleware/rate_limit.py

class RateLimitMiddleware(BaseHTTPMiddleware):
    EXCLUDED_PATHS: frozenset[str] = frozenset({"/health", "/v1/health", "/metrics"})

    async def dispatch(self, request: "Request", call_next: RequestResponseEndpoint) -> Response:
        if request.url.path in self.EXCLUDED_PATHS:
            return await call_next(request)
```

Excluded paths receive no `X-RateLimit-*` headers.

## Refund on 401

When the downstream application returns `401 Unauthorized`, the middleware refunds the account and endpoint buckets. This prevents expired or revoked tokens from consuming a legitimate user's rate limit budget.

```python
# Refund on 401 (invalid/expired token — not a real user request)
if response.status_code == _HTTP_UNAUTHORIZED:
    self.counter.refund(account_key)
    if endpoint_key is not None:
        self.counter.refund(endpoint_key)
```

The IP bucket is never refunded. This protects against brute-force attacks where an attacker sends many requests with bad tokens.

The `refund()` method removes the most recent timestamp from the deque:

```python
def refund(self, key: str) -> None:
    window = self._cache.get(key)
    if window:
        window.pop()
```

## Middleware Registration

The middleware is registered in `src/core/asgi.py` as part of the app factory. It sits between `RequestIDMiddleware` (outermost) and `CORSMiddleware` (innermost).

```python
# src/core/asgi.py

if settings.rate_limit.enabled:
    counter = SlidingWindowCounter(
        max_keys=settings.rate_limit.cache_max_size,
        key_ttl=settings.rate_limit.cache_ttl,
    )
    rl_config = RateLimitConfig(
        ip_limit=settings.rate_limit.ip.limit,
        ip_window=settings.rate_limit.ip.window_seconds,
        account_limit=settings.rate_limit.account.limit,
        account_window=settings.rate_limit.account.window_seconds,
        jwt_secret=settings.jwt.secret.get_secret_value(),
        jwt_algorithm=settings.jwt.algorithm,
        endpoint_rules=tuple(
            EndpointRule(
                methods=frozenset(r.methods),
                path_prefix=r.path_prefix,
                bucket_name=r.bucket_name,
                limit=r.limit,
                window_seconds=r.window_seconds,
            )
            for r in settings.rate_limit.endpoint_rules
        ),
    )
    app.add_middleware(RateLimitMiddleware, counter=counter, config=rl_config)
```

## See Also

- [Request Lifecycle](request-lifecycle.md) -- full middleware chain and request flow
- [ADR-011: Rate Limiter Strategy](../../../architecture/adr/011-rate-limiter-strategy.md) -- TTLCache decision, Redis migration plan
- [Configuration](../../../architecture/configuration.md) -- all environment variables reference
- [Auth and Security](../../../architecture/auth-and-security.md) -- JWT flow, token extraction
