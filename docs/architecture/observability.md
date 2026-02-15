# Observability

Logging, error tracking, request tracing, and health checks for operational visibility.

## Loguru Configuration

Structured logging with `loguru`, configured in `src/config.py`:

```python
def _format_log_record(record: loguru.Record) -> str:
    base = "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <red>[{level}]</red> | "
    if record["extra"].get("request_id"):
        base += "<yellow>[{extra[request_id]}]</yellow> | "
    base += "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan>: <green>{message}</green>\n"
    return base

logger.add(
    sys.stderr,
    format=_format_log_record,
    colorize=True,
    level=settings.logging_level,
    backtrace=True,
    diagnose=True,
)
```

### Log Output Example

```
2026-02-14 12:34:56 | [INFO] | [a1b2c3d4-...] | src.modules.auth.services:login:42: User authenticated via TON
2026-02-14 12:34:56 | [DEBUG] | [a1b2c3d4-...] | src.db.session:__aenter__:29: open db session
2026-02-14 12:34:57 | [ERROR] | [a1b2c3d4-...] | src.core.asgi:generic_exception_handler:73: An unexpected error occurred
```

### Configuration

| Setting | Env Variable | Default | Description |
|---------|-------------|---------|-------------|
| Log level | `LOGGING_LEVEL` | `INFO` | Minimum log level (DEBUG, INFO, WARNING, ERROR, CRITICAL) |

## Request Tracing

### RequestIDMiddleware

Every request gets a unique identifier for tracing through logs, responses, and error reports.

```mermaid
sequenceDiagram
    participant C as Client
    participant M as RequestIDMiddleware
    participant H as Handler
    participant L as Loguru

    C->>M: Request (optional X-Request-ID header)
    M->>M: Extract or generate UUID
    M->>M: Store in request.state.request_id
    M->>L: logger.contextualize(request_id=id)
    M->>H: Forward request
    H->>L: logger.info("...") (includes request_id)
    H-->>M: Response
    M-->>C: Response + X-Request-ID header
```

Implementation (`src/core/middleware/request_id.py`):

```python
class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id

        with logger.contextualize(request_id=request_id):
            response = await call_next(request)

        response.headers["X-Request-ID"] = request_id
        return response
```

### Behavior

| Scenario | X-Request-ID |
|----------|-------------|
| Client sends header | Use client's value (pass-through) |
| No header | Generate new UUID |
| Error response | Include in JSON body (`request_id` field) |
| Log entries | Automatically bound via loguru context |

## Sentry Integration

Error tracking and performance monitoring via Sentry SDK with async integrations.

### Configuration

```python
if sentry_dsn := settings.sentry.dsn.get_secret_value():
    sentry_init(
        dsn=sentry_dsn,
        environment=settings.environment,
        enable_tracing=settings.sentry.enable_tracing,
        traces_sample_rate=settings.sentry.traces_sample_rate,
        profiles_sample_rate=settings.sentry.profiles_sample_rate,
        integrations=[
            AsyncioIntegration(),
            AsyncPGIntegration(),
            LoguruIntegration(),
            SqlalchemyIntegration(),
        ],
    )
```

### Integrations

| Integration | What it captures |
|-------------|-----------------|
| `AsyncioIntegration` | Async task errors, coroutine lifecycle |
| `AsyncPGIntegration` | Database query spans, connection errors |
| `LoguruIntegration` | Log entries as Sentry breadcrumbs |
| `SqlalchemyIntegration` | ORM operation spans |

### Settings

| Setting | Env Variable | Default | Description |
|---------|-------------|---------|-------------|
| DSN | `SENTRY__DSN` | `""` (disabled) | Sentry project DSN |
| Tracing | `SENTRY__ENABLE_TRACING` | `true` | Enable performance tracing |
| Traces rate | `SENTRY__TRACES_SAMPLE_RATE` | `1.0` | Sample rate for traces (0.0-1.0) |
| Profiles rate | `SENTRY__PROFILES_SAMPLE_RATE` | `1.0` | Sample rate for profiling |

### Sampling Strategy

| Environment | Traces Rate | Profiles Rate |
|-------------|-------------|---------------|
| Development | `1.0` | `1.0` |
| Staging | `1.0` | `0.5` |
| Production | `0.1` - `0.5` | `0.1` |

## Health Checks

### Endpoint: `GET /v1/health`

Checks database connectivity by executing `SELECT 1`:

```python
@v1_router.get("/health")
@inject
async def health_route(
    db_session_maker: Annotated[AsyncSessionMaker, Depends(Provide[Container.db_session_maker])],
) -> dict[str, str]:
    async with db_session_maker as session:
        await session.execute(text("SELECT 1"))
    return {"status": "healthy"}
```

### Probe Mapping

| Probe | Endpoint | Check |
|-------|----------|-------|
| Liveness | `GET /v1/health` | Application is running |
| Readiness | `GET /v1/health` | Database is reachable |

### Rate Limiting

Health check endpoints are excluded from rate limiting:

```python
class RateLimitMiddleware(BaseHTTPMiddleware):
    EXCLUDED_PATHS: frozenset[str] = frozenset({"/health", "/v1/health"})
```

## Error Response Format

All error responses follow a consistent JSON structure:

```json
{
  "error": "NotFoundError",
  "detail": "Resource not found",
  "request_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
}
```

For validation errors, additional details are included:

```json
{
  "error": "ValidationError",
  "detail": "Request validation failed",
  "request_id": "a1b2c3d4-...",
  "extra": {
    "errors": [
      {"loc": ["body", "name"], "msg": "field required", "type": "value_error.missing"}
    ]
  }
}
```

### Error Types

| Exception | HTTP Code | When |
|-----------|-----------|------|
| `AppError` | 500 | Unexpected application error |
| `NotFoundError` | 404 | Resource not found |
| `ConflictError` | 409 | Duplicate resource |
| `ValidationError` | 422 | Business rule violation |
| `RateLimitExceededError` | 429 | Rate limit exceeded |
| `RequestValidationError` | 422 | Request body/query validation failure |
| `Exception` (unhandled) | 500 | Unexpected error (logged to Sentry) |

### Exception Handler Stack

```python
app.add_exception_handler(AppError, app_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)
```

`AppError` and its subclasses are caught first (most specific). Unhandled exceptions fall through to the generic handler, which returns a safe message without leaking internals.

## Middleware Stack

Middleware execution order (last added runs first on request):

```mermaid
graph TD
    REQ[Incoming Request] --> RID[RequestIDMiddleware]
    RID --> RL[RateLimitMiddleware]
    RL --> CORS[CORSMiddleware]
    CORS --> APP[Application / Router]
    APP --> CORS
    CORS --> RL
    RL --> RID
    RID --> RES[Outgoing Response]
```

| Order | Middleware | Purpose |
|-------|-----------|---------|
| 1 (outermost) | `RequestIDMiddleware` | Generate/extract X-Request-ID, bind to logs |
| 2 | `RateLimitMiddleware` | Token bucket rate limiting per IP |
| 3 (innermost) | `CORSMiddleware` | Handle preflight requests, CORS headers |

## Future: Prometheus Metrics

When operational monitoring is needed beyond Sentry:

- Request count by endpoint and status code
- Request duration histograms
- Database connection pool utilization
- WebSocket connection count
- Event bus handler execution time

Implementation via `prometheus-fastapi-instrumentator` or custom middleware.
