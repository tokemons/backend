import time
from unittest.mock import patch

import jwt
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from src.core.middleware.rate_limit import (
    BucketCheckResult,
    EndpointRule,
    RateLimitConfig,
    RateLimitMiddleware,
    SlidingWindowCounter,
)

JWT_SECRET = "test-secret-that-is-long-enough-for-hs256"
JWT_ALGORITHM = "HS256"


def _make_token(sub: str = "user-123") -> str:
    return jwt.encode({"sub": sub, "type": "access"}, JWT_SECRET, algorithm=JWT_ALGORITHM)


def _make_config(
    ip_limit: int = 10,
    ip_window: int = 60,
    account_limit: int = 5,
    account_window: int = 60,
    endpoint_rules: tuple[EndpointRule, ...] = (),
) -> RateLimitConfig:
    return RateLimitConfig(
        ip_limit=ip_limit,
        ip_window=ip_window,
        account_limit=account_limit,
        account_window=account_window,
        jwt_secret=JWT_SECRET,
        jwt_algorithm=JWT_ALGORITHM,
        endpoint_rules=endpoint_rules,
    )


def _make_app(
    counter: SlidingWindowCounter,
    config: RateLimitConfig,
) -> Starlette:
    async def homepage(_request: Request) -> JSONResponse:
        return JSONResponse({"ok": True})

    async def health(_request: Request) -> JSONResponse:
        return JSONResponse({"status": "healthy"})

    async def auth_endpoint(_request: Request) -> JSONResponse:
        return JSONResponse({"token": "abc"})

    async def protected(_request: Request) -> JSONResponse:
        return JSONResponse({"ok": True}, status_code=401)

    app = Starlette(
        routes=[
            Route("/v1/creatures/species", homepage),
            Route("/v1/auth/login", auth_endpoint, methods=["POST"]),
            Route("/v1/protected", protected),
            Route("/health", health),
            Route("/v1/health", health),
        ],
    )
    app.add_middleware(RateLimitMiddleware, counter=counter, config=config)
    return app


class TestSlidingWindowCounter:
    def test_allow_within_limit(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        result = counter.check("test", limit=5, window_seconds=60)
        assert result.allowed is True
        assert result.remaining == 4

    def test_deny_on_exceed(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        for _ in range(5):
            counter.check("test", limit=5, window_seconds=60)
        result = counter.check("test", limit=5, window_seconds=60)
        assert result.allowed is False
        assert result.remaining == 0
        assert result.retry_after >= 1

    def test_window_expiry(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        base_time = time.monotonic()

        with patch("src.core.middleware.rate_limit.time") as mock_time:
            mock_time.monotonic.return_value = base_time
            mock_time.time.return_value = time.time()
            for _ in range(5):
                counter.check("test", limit=5, window_seconds=2)

            result = counter.check("test", limit=5, window_seconds=2)
            assert result.allowed is False

            # Advance time past window
            mock_time.monotonic.return_value = base_time + 3
            mock_time.time.return_value = time.time() + 3
            result = counter.check("test", limit=5, window_seconds=2)
            assert result.allowed is True

    def test_refund(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        for _ in range(5):
            counter.check("test", limit=5, window_seconds=60)
        # Should be at limit
        result = counter.check("test", limit=5, window_seconds=60)
        assert result.allowed is False

        counter.refund("test")
        result = counter.check("test", limit=5, window_seconds=60)
        assert result.allowed is True

    def test_refund_nonexistent_key(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        # Should not raise
        counter.refund("nonexistent")

    def test_independent_keys(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        for _ in range(5):
            counter.check("key_a", limit=5, window_seconds=60)
        result_a = counter.check("key_a", limit=5, window_seconds=60)
        assert result_a.allowed is False

        result_b = counter.check("key_b", limit=5, window_seconds=60)
        assert result_b.allowed is True

    def test_retry_after_calculation(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        for _ in range(5):
            counter.check("test", limit=5, window_seconds=60)
        result = counter.check("test", limit=5, window_seconds=60)
        assert result.retry_after >= 1
        assert result.retry_after <= 61

    def test_bucket_check_result_fields(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        result = counter.check("my_key", limit=10, window_seconds=60)
        assert result.bucket_name == "my_key"
        assert result.limit == 10
        assert result.remaining == 9
        assert result.reset_at > 0
        assert result.retry_after == 0


class TestEndpointRuleMatching:
    def _make_middleware(self, rules: tuple[EndpointRule, ...]) -> RateLimitMiddleware:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        config = _make_config(endpoint_rules=rules)
        app = _make_app(counter, config)
        # Access the middleware instance from the app's middleware stack
        return RateLimitMiddleware(app, counter=counter, config=config)

    def test_post_auth_match(self) -> None:
        rule = EndpointRule(
            methods=frozenset({"POST"}),
            path_prefix="/v1/auth",
            bucket_name="post_auth",
            limit=10,
            window_seconds=60,
        )
        mw = self._make_middleware((rule,))
        result = mw._match_endpoint_rule("POST", "/v1/auth/login")
        assert result is not None
        assert result.bucket_name == "post_auth"

    def test_get_creatures_match(self) -> None:
        rule = EndpointRule(
            methods=frozenset({"GET"}),
            path_prefix="/v1/creatures",
            bucket_name="get_creatures",
            limit=60,
            window_seconds=60,
        )
        mw = self._make_middleware((rule,))
        result = mw._match_endpoint_rule("GET", "/v1/creatures/species")
        assert result is not None
        assert result.bucket_name == "get_creatures"

    def test_first_match_wins(self) -> None:
        rule1 = EndpointRule(
            methods=frozenset({"POST"}),
            path_prefix="/v1/auth",
            bucket_name="post_auth",
            limit=10,
            window_seconds=60,
        )
        rule2 = EndpointRule(
            methods=frozenset({"POST", "PUT", "DELETE", "PATCH"}),
            path_prefix="/v1/",
            bucket_name="mutate_other",
            limit=40,
            window_seconds=60,
        )
        mw = self._make_middleware((rule1, rule2))
        result = mw._match_endpoint_rule("POST", "/v1/auth/login")
        assert result is not None
        assert result.bucket_name == "post_auth"

    def test_unmatched_method(self) -> None:
        rule = EndpointRule(
            methods=frozenset({"POST"}),
            path_prefix="/v1/auth",
            bucket_name="post_auth",
            limit=10,
            window_seconds=60,
        )
        mw = self._make_middleware((rule,))
        result = mw._match_endpoint_rule("GET", "/v1/auth/me")
        assert result is None

    def test_no_rules(self) -> None:
        mw = self._make_middleware(())
        result = mw._match_endpoint_rule("GET", "/v1/creatures/species")
        assert result is None


class TestStrictestResult:
    def test_picks_lowest_ratio(self) -> None:
        a = BucketCheckResult(allowed=True, bucket_name="ip", limit=300, remaining=290, reset_at=0, retry_after=0)
        b = BucketCheckResult(allowed=True, bucket_name="account", limit=200, remaining=10, reset_at=0, retry_after=0)
        result = RateLimitMiddleware._strictest_result(a, b)
        assert result.bucket_name == "account"

    def test_single_result(self) -> None:
        a = BucketCheckResult(allowed=True, bucket_name="ip", limit=300, remaining=290, reset_at=0, retry_after=0)
        result = RateLimitMiddleware._strictest_result(a)
        assert result.bucket_name == "ip"

    def test_none_results_ignored(self) -> None:
        a = BucketCheckResult(allowed=True, bucket_name="ip", limit=300, remaining=290, reset_at=0, retry_after=0)
        result = RateLimitMiddleware._strictest_result(a, None, None)
        assert result.bucket_name == "ip"


class TestRateLimitMiddleware:
    def test_excluded_paths_no_headers(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        config = _make_config()
        app = _make_app(counter, config)
        client = TestClient(app)

        resp = client.get("/health")
        assert resp.status_code == 200
        assert "X-RateLimit-Limit" not in resp.headers

    def test_excluded_v1_health(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        config = _make_config()
        app = _make_app(counter, config)
        client = TestClient(app)

        resp = client.get("/v1/health")
        assert resp.status_code == 200
        assert "X-RateLimit-Limit" not in resp.headers

    def test_success_response_has_headers(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        config = _make_config()
        app = _make_app(counter, config)
        client = TestClient(app)

        resp = client.get("/v1/creatures/species")
        assert resp.status_code == 200
        assert "X-RateLimit-Limit" in resp.headers
        assert "X-RateLimit-Remaining" in resp.headers
        assert "X-RateLimit-Reset" in resp.headers
        assert "Retry-After" not in resp.headers

    def test_ip_rate_limit_429(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        config = _make_config(ip_limit=3)
        app = _make_app(counter, config)
        client = TestClient(app)

        for _ in range(3):
            resp = client.get("/v1/creatures/species")
            assert resp.status_code == 200

        resp = client.get("/v1/creatures/species")
        assert resp.status_code == 429
        body = resp.json()
        assert body["error"] == "rate_limited"
        assert "retry_after" in body
        assert "bucket" in body
        assert "Retry-After" in resp.headers

    def test_account_rate_limit_429(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        config = _make_config(ip_limit=100, account_limit=2)
        app = _make_app(counter, config)
        client = TestClient(app)
        token = _make_token()

        for _ in range(2):
            resp = client.get("/v1/creatures/species", headers={"Authorization": f"Bearer {token}"})
            assert resp.status_code == 200

        resp = client.get("/v1/creatures/species", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 429
        body = resp.json()
        assert body["error"] == "rate_limited"

    def test_endpoint_rate_limit_429(self) -> None:
        rule = EndpointRule(
            methods=frozenset({"POST"}),
            path_prefix="/v1/auth",
            bucket_name="post_auth",
            limit=1,
            window_seconds=60,
        )
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        config = _make_config(ip_limit=100, account_limit=100, endpoint_rules=(rule,))
        app = _make_app(counter, config)
        client = TestClient(app)
        token = _make_token()

        resp = client.post("/v1/auth/login", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200

        resp = client.post("/v1/auth/login", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 429
        body = resp.json()
        assert body["bucket"] == "post_auth"

    def test_cookie_token_extraction(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        config = _make_config(ip_limit=100, account_limit=2)
        app = _make_app(counter, config)
        client = TestClient(app, cookies={"access_token": _make_token()})

        for _ in range(2):
            resp = client.get("/v1/creatures/species")
            assert resp.status_code == 200

        resp = client.get("/v1/creatures/species")
        assert resp.status_code == 429

    def test_invalid_token_treated_as_anonymous(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        config = _make_config(ip_limit=100, account_limit=1)
        app = _make_app(counter, config)
        client = TestClient(app)

        # Invalid JWT — should be treated as anonymous (IP-only limiting)
        resp = client.get("/v1/creatures/species", headers={"Authorization": "Bearer invalid.jwt.token"})
        assert resp.status_code == 200

    def test_401_refund(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        config = _make_config(ip_limit=100, account_limit=2)
        app = _make_app(counter, config)
        client = TestClient(app)
        token = _make_token()

        # /v1/protected returns 401 — should refund account bucket
        resp = client.get("/v1/protected", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 401

        # Two more requests should still work (first was refunded)
        for _ in range(2):
            resp = client.get("/v1/creatures/species", headers={"Authorization": f"Bearer {token}"})
            assert resp.status_code == 200

    def test_429_body_format(self) -> None:
        counter = SlidingWindowCounter(max_keys=100, key_ttl=120)
        config = _make_config(ip_limit=1)
        app = _make_app(counter, config)
        client = TestClient(app)

        client.get("/v1/creatures/species")
        resp = client.get("/v1/creatures/species")

        assert resp.status_code == 429
        body = resp.json()
        assert set(body.keys()) == {"error", "retry_after", "bucket", "request_id"}
        assert body["error"] == "rate_limited"
        assert isinstance(body["retry_after"], int)
