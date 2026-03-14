# Dependency Injection

Tokemons API uses [Dishka](https://dishka.readthedocs.io/) for dependency injection. This page explains how providers, scopes, and route classes work together so you can add new dependencies or override them in tests.

## How It Fits Together

The DI container is assembled at application startup in `get_app()`:

```python
# src/core/asgi.py
from dishka import make_async_container
from starlette_dishka import StarletteProvider, setup_dishka
from src.modules.auth.providers import AuthProvider, RequestProvider

container = make_async_container(AuthProvider(), RequestProvider(), StarletteProvider())
setup_dishka(container, app)
```

`setup_dishka` attaches the container to `app.state.dishka_container` and creates a request-scoped sub-container for every incoming HTTP request.

## Providers

Providers group related factory methods. Each method is decorated with `@provide` and declares a `scope`.

### AuthProvider (APP scope)

Singletons created once at startup. They live for the entire application lifetime.

```python
# src/modules/auth/providers.py
class AuthProvider(Provider):
    """APP-scoped singletons: created once at startup."""

    @provide(scope=Scope.APP)
    def jwt_service(self) -> JWTService:
        return JWTService(
            secret=settings.jwt.secret.get_secret_value(),
            algorithm=settings.jwt.algorithm,
            access_token_ttl_minutes=settings.jwt.access_token_ttl_minutes,
            refresh_token_ttl_days=settings.jwt.refresh_token_ttl_days,
            cookie_secure=settings.jwt.cookie_secure,
            cookie_samesite=settings.jwt.cookie_samesite,
        )

    @provide(scope=Scope.APP)
    def ton_proof_service(self) -> TonProofService:
        return TonProofService(
            proof_ttl_seconds=settings.ton.proof_ttl_seconds,
            allowed_domains=settings.ton.allowed_domains,
        )
```

Every `Scope.APP` dependency is instantiated once and shared across all requests.

### RequestProvider (REQUEST scope)

Per-request objects. The container creates them when first requested and destroys them at the end of the HTTP request.

```python
# src/modules/auth/providers.py
class RequestProvider(Provider):
    """REQUEST-scoped: created per HTTP request."""

    @provide(scope=Scope.REQUEST)
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with AsyncSessionMaker() as session:
            yield session

    @provide(scope=Scope.REQUEST)
    def user_repository(self, session: AsyncSession) -> UserRepository:
        return UserRepository(session)

    @provide(scope=Scope.REQUEST)
    async def current_user(
        self,
        request: Request,
        session: AsyncSession,
        jwt_service: JWTService,
    ) -> User:
        return await resolve_current_user(request, session, jwt_service)
```

Request-scoped factories can depend on APP-scoped singletons. Dishka resolves the dependency graph automatically.

### Scope Summary

| Scope | Lifetime | Examples |
|-------|----------|----------|
| `Scope.APP` | Application startup to shutdown | `JWTService`, `TonProofService`, `TelegramAuthService` |
| `Scope.REQUEST` | Single HTTP request | `AsyncSession`, `UserRepository`, `AuthService`, `User` |

## Using Dependencies in Routes

### `FromDishka[T]`

Declare a dependency with `FromDishka[T]` as a parameter type hint. Dishka resolves and injects the value before the endpoint runs.

```python
# src/modules/characters/routers.py
from dishka import FromDishka

@router.get("/me")
async def get_my_character(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    return await services.get_my_character(session, user.id)
```

`FromDishka[User]` resolves to the `current_user` provider. `FromDishka[User | None]` resolves to the `optional_user` provider. `FromDishka[AsyncSession]` resolves to the request-scoped session.

### Multiple Dependencies

A single endpoint can request as many dependencies as needed:

```python
# src/modules/auth/routers/auth.py
@auth_router.post("/ton-proof")
async def login_ton(
    data: TonProofRequest,
    response: Response,
    service: FromDishka[AuthService],
    session: FromDishka[AsyncSession],
    current_user: FromDishka[User | None],
) -> TokenResponse:
    result = await service.login_ton(data, response, current_user=current_user)
    await session.commit()
    return result
```

Plain FastAPI parameters (`data: TonProofRequest`, `response: Response`) coexist with `FromDishka` parameters. Dishka only touches parameters annotated with `FromDishka`.

## Route Classes

### `DishkaRoute`

The base route class that calls `inject()` on every endpoint automatically. You do not need to manually decorate each endpoint.

```python
# src/core/di.py
class DishkaRoute(APIRoute):
    """APIRoute subclass that automatically applies inject() to endpoints."""

    def __init__(self, path, endpoint, **kwargs):
        endpoint = inject(endpoint)
        super().__init__(path, endpoint, **kwargs)
```

### `AuthAwareDishkaRoute`

Extends `DishkaRoute` with automatic OpenAPI security markers. It inspects `FromDishka[User]` / `FromDishka[User | None]` hints and sets the correct security scheme.

```python
# src/core/openapi.py
class AuthAwareDishkaRoute(DishkaRoute):
    """DishkaRoute subclass that sets OpenAPI security markers automatically."""

    def __init__(self, path, endpoint, **kwargs):
        auth_level = _classify_endpoint_auth(endpoint)
        if auth_level != "public":
            security = _SECURITY_REQUIRED if auth_level == "required" else _SECURITY_OPTIONAL
            openapi_extra = kwargs.get("openapi_extra") or {}
            openapi_extra["security"] = security
            kwargs["openapi_extra"] = openapi_extra
        endpoint = inject(endpoint)
        super(DishkaRoute, self).__init__(path, endpoint, **kwargs)
```

All module routers use `AuthAwareDishkaRoute`:

```python
# src/modules/characters/routers.py
router = APIRouter(prefix="/characters", tags=["characters"], route_class=AuthAwareDishkaRoute)
```

The `v1_router` in `src/core/api/routers.py` also uses it as the default route class.

### Auth Classification

| Endpoint hint | Auth level | OpenAPI behavior |
|---|---|---|
| `FromDishka[User]` | `required` | Lock icon, 401 if missing |
| `FromDishka[User | None]` | `optional` | Lock icon (optional), works without token |
| No `User` dependency | `public` | No lock icon |

## Testing with DI

### Integration Tests: Override Provider

Integration tests replace the database session with a test-scoped session wrapped in a rollback transaction.

```python
# tests/conftest.py
class _TestSessionProvider(Provider):
    """Override REQUEST-scoped session with the test transaction session."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__()
        self._session = session

    @provide(scope=Scope.REQUEST)
    async def session(self) -> AsyncIterator[AsyncSession]:
        yield self._session
```

The `test_app` fixture builds a new container with the override provider appended last. Dishka uses last-registered-wins for duplicate types.

```python
# tests/conftest.py
@pytest.fixture
def test_app(session: AsyncSession) -> FastAPI:
    app = get_app()
    test_container = make_async_container(
        AuthProvider(),
        RequestProvider(),
        StarletteProvider(),
        _TestSessionProvider(session),
    )
    app.state.dishka_container = test_container
    return app
```

The `api_client` fixture wraps the test app in `httpx.AsyncClient`:

```python
# tests/conftest.py
@pytest.fixture
async def api_client(test_app: FastAPI) -> AsyncGenerator[AsyncClient]:
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://0.0.0.0/") as client:
        yield client
```

### Unit Tests: FakeSessionMaker

Unit tests that construct services directly can use `FakeSessionMaker` to avoid real database connections.

```python
# tests/mimic/session.py
class FakeSessionMaker:
    """A session maker that returns the test session for transaction isolation."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def __aenter__(self) -> AsyncSession:
        return self._session

    async def __aexit__(self, *args: object) -> None:
        pass
```

`FakeSessionMaker` implements the same async context manager interface as `AsyncSessionMaker` (`src/db/session.py`). Pass it anywhere a session maker is expected.

### Test Strategy Summary

| Test type | DI approach | Session source |
|---|---|---|
| Integration (`api_client`) | `_TestSessionProvider` overrides the container | Savepoint on shared connection |
| Unit (direct service calls) | No container, manual construction | `FakeSessionMaker` or mock |

## Adding a New Provider

1. Create a `providers.py` file in your module directory.
2. Define a `Provider` subclass with `@provide`-decorated methods.
3. Register it in `src/core/asgi.py` inside `make_async_container(...)`.
4. If the new provider introduces a REQUEST-scoped type used in tests, add an override to `_TestSessionProvider` or create a similar test provider in `tests/conftest.py`.

## See Also

- [Architecture Overview](../../../architecture/overview.md) -- request lifecycle, tech stack
- [Transactions and Sessions](../../../architecture/transactions-and-sessions.md) -- session lifecycle, commit boundaries
- [Testing Strategy](../../../architecture/testing.md) -- fixture hierarchy, mock patterns
- [Local Development Setup](../getting-started/setup.md) -- environment setup, running tests
