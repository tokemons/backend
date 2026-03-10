import time
from collections import deque
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

import jwt
from cachetools import TTLCache
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

if TYPE_CHECKING:
    from starlette.requests import Request
    from starlette.types import ASGIApp

__all__ = ("EndpointRule", "RateLimitConfig", "RateLimitMiddleware", "SlidingWindowCounter")

_HTTP_UNAUTHORIZED = 401


@dataclass(frozen=True)
class EndpointRule:
    methods: frozenset[str]
    path_prefix: str
    bucket_name: str
    limit: int
    window_seconds: int


@dataclass
class BucketCheckResult:
    allowed: bool
    bucket_name: str
    limit: int
    remaining: int
    reset_at: float
    retry_after: int


@runtime_checkable
class RateLimiterProtocol(Protocol):
    def check(self, key: str, limit: int, window_seconds: int) -> BucketCheckResult: ...
    def refund(self, key: str) -> None: ...


class SlidingWindowCounter:
    """Sliding window log rate limiter using deque + TTLCache."""

    def __init__(self, max_keys: int, key_ttl: int) -> None:
        self._cache: TTLCache[str, deque[float]] = TTLCache(maxsize=max_keys, ttl=key_ttl)

    def check(self, key: str, limit: int, window_seconds: int) -> BucketCheckResult:
        now_mono = time.monotonic()
        now_wall = time.time()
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
            remaining = limit - len(window)
            reset_at = now_wall + window_seconds
            return BucketCheckResult(
                allowed=True,
                bucket_name=key,
                limit=limit,
                remaining=remaining,
                reset_at=reset_at,
                retry_after=0,
            )

        # Denied — oldest entry determines when a slot frees up
        oldest = window[0]
        retry_after = max(1, int(oldest + window_seconds - now_mono) + 1)
        reset_at = now_wall + retry_after
        return BucketCheckResult(
            allowed=False,
            bucket_name=key,
            limit=limit,
            remaining=0,
            reset_at=reset_at,
            retry_after=retry_after,
        )

    def refund(self, key: str) -> None:
        window = self._cache.get(key)
        if window:
            window.pop()


@dataclass(frozen=True)
class RateLimitConfig:
    ip_limit: int
    ip_window: int
    account_limit: int
    account_window: int
    jwt_secret: str
    jwt_algorithm: str
    endpoint_rules: tuple[EndpointRule, ...]


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Multi-level rate limiting middleware: IP → Account → Endpoint."""

    EXCLUDED_PATHS: frozenset[str] = frozenset({"/health", "/v1/health", "/metrics"})

    def __init__(self, app: "ASGIApp", counter: RateLimiterProtocol, config: RateLimitConfig) -> None:
        super().__init__(app)
        self.counter = counter
        self.config = config

    async def dispatch(self, request: "Request", call_next: RequestResponseEndpoint) -> Response:
        if request.url.path in self.EXCLUDED_PATHS:
            return await call_next(request)

        client_ip = self._get_client_ip(request)

        # Level 1: IP rate limit
        ip_result = self.counter.check(f"ip:{client_ip}", self.config.ip_limit, self.config.ip_window)
        if not ip_result.allowed:
            return self._build_429(ip_result, request)

        # Extract user ID from JWT (no DB call)
        user_id = self._extract_user_id(request)

        if user_id is None:
            response = await call_next(request)
            self._set_headers(response, ip_result)
            return response

        # Level 2: Account rate limit
        account_key = f"account:{user_id}"
        account_result = self.counter.check(account_key, self.config.account_limit, self.config.account_window)
        if not account_result.allowed:
            return self._build_429(account_result, request)

        # Level 3: Endpoint rate limit
        endpoint_result: BucketCheckResult | None = None
        endpoint_key: str | None = None
        rule = self._match_endpoint_rule(request.method, request.url.path)
        if rule is not None:
            endpoint_key = f"endpoint:{user_id}:{rule.bucket_name}"
            endpoint_result = self.counter.check(endpoint_key, rule.limit, rule.window_seconds)
            if not endpoint_result.allowed:
                return self._build_429(endpoint_result, request)

        response = await call_next(request)

        # Refund on 401 (invalid/expired token — not a real user request)
        if response.status_code == _HTTP_UNAUTHORIZED:
            self.counter.refund(account_key)
            if endpoint_key is not None:
                self.counter.refund(endpoint_key)

        # Set headers from strictest bucket
        results = [ip_result, account_result]
        if endpoint_result is not None:
            results.append(endpoint_result)
        strictest = self._strictest_result(ip_result, account_result, endpoint_result)
        self._set_headers(response, strictest)
        return response

    def _extract_user_id(self, request: "Request") -> str | None:
        token = request.cookies.get("access_token")
        if not token:
            auth_header = request.headers.get("Authorization")
            if auth_header and auth_header.startswith("Bearer "):
                token = auth_header[len("Bearer ") :]
        if not token:
            return None
        try:
            payload: dict[str, object] = jwt.decode(
                token,
                self.config.jwt_secret,
                algorithms=[self.config.jwt_algorithm],
            )
            sub = payload.get("sub")
            return str(sub) if sub is not None else None
        except jwt.InvalidTokenError:
            return None

    def _match_endpoint_rule(self, method: str, path: str) -> EndpointRule | None:
        upper_method = method.upper()
        for rule in self.config.endpoint_rules:
            if upper_method in rule.methods and path.startswith(rule.path_prefix):
                return rule
        return None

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

    @staticmethod
    def _set_headers(response: Response, result: BucketCheckResult) -> None:
        response.headers["X-RateLimit-Limit"] = str(result.limit)
        response.headers["X-RateLimit-Remaining"] = str(result.remaining)
        response.headers["X-RateLimit-Reset"] = str(int(result.reset_at))

    @staticmethod
    def _build_429(result: BucketCheckResult, request: "Request") -> JSONResponse:
        # Extract short bucket name from key like "ip:1.2.3.4" or "endpoint:uid:post_auth"
        bucket_name = result.bucket_name.rsplit(":", maxsplit=1)[-1]
        return JSONResponse(
            status_code=429,
            content={
                "error": "rate_limited",
                "retry_after": result.retry_after,
                "bucket": bucket_name,
                "request_id": getattr(request.state, "request_id", None),
            },
            headers={
                "X-RateLimit-Limit": str(result.limit),
                "X-RateLimit-Remaining": "0",
                "X-RateLimit-Reset": str(int(result.reset_at)),
                "Retry-After": str(result.retry_after),
            },
        )

    @staticmethod
    def _get_client_ip(request: "Request") -> str:
        """Extract client IP, considering proxy headers."""
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()

        real_ip = request.headers.get("X-Real-IP")
        if real_ip:
            return real_ip.strip()

        if request.client:
            return request.client.host

        return "unknown"
