# Request Lifecycle

Every HTTP request passes through a fixed middleware chain, acquires a database session, delegates work to services, and commits exactly once in the router. This page explains each stage and what happens when things go wrong.

## Full Request Cycle

```mermaid
sequenceDiagram
    participant C as Client
    participant RID as RequestIDMiddleware
    participant RL as RateLimitMiddleware
    participant CORS as CORSMiddleware
    participant R as Router
    participant DI as Dishka (DI)
    participant S as Service
    participant Repo as Repository
    participant DB as PostgreSQL

    C->>RID: HTTP Request
    RID->>RID: Generate/extract X-Request-ID
    RID->>RID: Bind request_id to loguru context

    RID->>RL: Forward request
    RL->>RL: Check IP bucket
    alt IP rate limited
        RL-->>C: 429 + Retry-After
    end
    RL->>RL: Decode JWT, check account bucket
    RL->>RL: Match endpoint rule, check endpoint bucket
    alt Account or endpoint rate limited
        RL-->>C: 429 + Retry-After
    end

    RL->>CORS: Forward request
    CORS->>R: Forward request

    R->>DI: Resolve AsyncSession, User, services
    DI-->>R: session, user, ...

    R->>S: service.do_work(session, ...)
    S->>Repo: repo.create(data) / repo.get(id)
    Repo->>DB: INSERT/UPDATE (flush)
    DB-->>Repo: rows + PKs
    Repo-->>S: ReadDTO
    S-->>R: result

    R->>DB: session.commit()
    DB-->>R: Transaction committed
    R-->>C: JSON Response + X-Request-ID + X-RateLimit-*
```

## Middleware Stack

Middleware is added in `src/core/asgi.py` via `app.add_middleware()`. Starlette executes middleware in reverse registration order: the last added middleware runs first on the request.

```python
# src/core/asgi.py

# Middleware order: last added runs first on request
# 1. CORS (innermost - handles preflight)
app.add_middleware(CORSMiddleware, ...)

# 2. Rate limiting (reject early if rate limited)
app.add_middleware(RateLimitMiddleware, counter=counter, config=rl_config)

# 3. Request ID (outermost - runs first, generates/tracks request IDs)
app.add_middleware(RequestIDMiddleware)
```

Execution order for an incoming request:

| Order | Middleware | Purpose | File |
|-------|-----------|---------|------|
| 1 | `RequestIDMiddleware` | Generate UUID, store in `request.state`, bind to loguru | `src/core/middleware/request_id.py` |
| 2 | `RateLimitMiddleware` | Three-level sliding window check: IP, account, endpoint | `src/core/middleware/rate_limit.py` |
| 3 | `CORSMiddleware` | CORS headers, preflight handling | Starlette built-in |

The response travels back through the same stack in reverse. `RequestIDMiddleware` adds `X-Request-ID` to the response. `RateLimitMiddleware` adds `X-RateLimit-*` headers.

## Session Acquisition

The router does not manually create sessions. Dishka injects `AsyncSession` as a request-scoped dependency.

```python
# src/modules/characters/routers.py

@router.post("/me", status_code=status.HTTP_201_CREATED)
async def create_character(
    data: PlayerCharacterCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    result = await services.create_character(session, user.id, data)
    await session.commit()
    return result
```

`AsyncSessionMaker` configures the engine with `autoflush=False` and `autocommit=False`. No SQL runs until code explicitly calls `flush()` or `commit()`.

```python
# src/db/session.py

class AsyncSessionMaker:
    _engine = create_async_engine(
        url=settings.db.get_url().get_secret_value(),
        pool_pre_ping=True,
        pool_size=8, max_overflow=4,
        pool_timeout=10, pool_recycle=300,
    )
    _sessionmaker = async_sessionmaker(
        bind=_engine, autoflush=False, autocommit=False,
    )
```

## Service Calls: Flush, Not Commit

Services receive the session, execute business logic, and call `flush()` to send SQL to the database. They never call `commit()`.

`flush()` sends SQL statements and assigns primary keys but keeps the transaction open. The data is visible within the same session but not persisted to disk.

| Operation | Effect | Transaction state |
|-----------|--------|-------------------|
| `flush()` | Sends SQL, assigns PKs | Open, rollback possible |
| `commit()` | Finalizes transaction | Closed, changes permanent |

This separation lets the router coordinate multiple services atomically. If any service raises, everything rolls back.

## Commit Boundary in the Router

The router is the single place that calls `session.commit()`. One request, one commit, one transaction boundary.

```python
# src/modules/characters/routers.py

@router.patch("/me")
async def update_character(
    data: PlayerCharacterUpdateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    result = await services.update_character(session, user.id, data)
    await session.commit()
    return result
```

Read-only endpoints skip `commit()` entirely. The session closes without persisting anything.

```python
@router.get("/me")
async def get_my_character(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    return await services.get_my_character(session, user.id)
```

## Error Path: Rollback and Exception Handlers

When a service or repository raises an exception, the session context manager rolls back the transaction automatically. The exception then propagates to one of three registered handlers.

```python
# src/core/asgi.py

app.add_exception_handler(AppError, app_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)
```

```mermaid
flowchart TD
    A[Service raises exception] --> B{Exception type?}
    B -->|AppError subclass| C[app_exception_handler]
    B -->|RequestValidationError| D[validation_exception_handler]
    B -->|Any other Exception| E[generic_exception_handler]

    C --> F["JSON: status from exc.status_code, error class name, detail, request_id"]
    D --> G["JSON: 422, validation errors list, request_id"]
    E --> H["JSON: 500, generic message, request_id"]

    A --> R[session.__aexit__ rollback]
    R --> B
```

Exception hierarchy defined in `src/core/exceptions.py`:

| Exception | HTTP Status | Default detail |
|-----------|-------------|----------------|
| `NotFoundError` | 404 | Resource not found |
| `ConflictError` | 409 | Resource already exists |
| `ValidationError` | 422 | Validation error |
| `RateLimitExceededError` | 429 | Rate limit exceeded |
| `AuthenticationError` | 401 | Authentication failed |
| `ForbiddenError` | 403 | Forbidden |

Every error response includes `request_id` for tracing.

## WebSocket: Session Per Message

WebSocket connections are long-lived. Holding a database session for the entire connection would exhaust the pool. Instead, each message that touches the database opens its own session via `container()`.

```python
# src/modules/battles/ws_handler.py

async def _handle_action(
    character_id: UUID,
    message: WSMessage,
    websocket: WebSocket,
    container: AsyncContainer,
) -> None:
    # ...
    async with container() as request_scope:
        session = await request_scope.get(AsyncSession)
        try:
            result = await battle_service.submit_action(
                session, battle_session_manager, event_bus,
                character_id, action_dto,
            )
            await session.commit()
        except Exception as exc:
            await _send_error(websocket, "ACTION_FAILED", str(exc), message.request_id)
            return
    # Send results via WebSocket (outside transaction)
```

Key differences from HTTP:

| Aspect | HTTP | WebSocket |
|--------|------|-----------|
| Session lifetime | One per request | One per message |
| Session source | Dishka request scope | `container()` manual scope |
| Middleware | Full stack (RequestID, RateLimit, CORS) | Not applied (WS route is outside HTTP middleware) |
| Auth | Per-request via Dishka providers | Once at connection, then reuse `character_id` |
| Error response | JSON via exception handlers | `WSResponse` with `error=True` |

The WS endpoint is registered outside the middleware stack:

```python
# src/core/asgi.py

app.add_api_websocket_route("/v1/ws/game", websocket_handler)
```

Authentication happens once when the connection opens. The handler extracts a JWT from query params, resolves the user and character, then enters a message loop. Each message is routed by namespace (`battle.*`) to the appropriate handler.

## See Also

- [transactions-and-sessions.md](../../../architecture/transactions-and-sessions.md) -- transaction boundaries, savepoints, anti-patterns
- [database.md](../../../architecture/database.md) -- ER diagram, indexes, migrations
- [auth-and-security.md](../../../architecture/auth-and-security.md) -- JWT flow, RBAC, TON/Telegram auth
- [error-handling.md](error-handling.md) -- exception hierarchy, error response format
- [real-time.md](../../../architecture/real-time.md) -- WebSocket protocol, battle sessions
