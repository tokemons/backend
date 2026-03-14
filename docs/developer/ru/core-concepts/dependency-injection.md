# Dependency Injection

Tokemons API использует [Dishka](https://dishka.readthedocs.io/) для внедрения зависимостей. Эта страница объясняет, как провайдеры, scope и route-классы работают вместе, чтобы вы могли добавлять новые зависимости или подменять их в тестах.

## Как всё связано

DI-контейнер собирается при старте приложения в `get_app()`:

```python
# src/core/asgi.py
from dishka import make_async_container
from starlette_dishka import StarletteProvider, setup_dishka
from src.modules.auth.providers import AuthProvider, RequestProvider

container = make_async_container(AuthProvider(), RequestProvider(), StarletteProvider())
setup_dishka(container, app)
```

`setup_dishka` привязывает контейнер к `app.state.dishka_container` и создаёт request-scoped подконтейнер для каждого входящего HTTP-запроса.

## Providers

Provider группирует связанные фабричные методы. Каждый метод декорирован `@provide` и объявляет `scope`.

### AuthProvider (APP scope)

Синглтоны, создаваемые один раз при запуске. Живут всё время работы приложения.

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

Каждая зависимость с `Scope.APP` создаётся один раз и переиспользуется во всех запросах.

### RequestProvider (REQUEST scope)

Объекты, создаваемые на каждый запрос. Контейнер создаёт их при первом обращении и уничтожает в конце HTTP-запроса.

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

Request-scoped фабрики могут зависеть от APP-scoped синглтонов. Dishka разрешает граф зависимостей автоматически.

### Сводка по scope

| Scope | Время жизни | Примеры |
|-------|-------------|---------|
| `Scope.APP` | От старта приложения до завершения | `JWTService`, `TonProofService`, `TelegramAuthService` |
| `Scope.REQUEST` | Один HTTP-запрос | `AsyncSession`, `UserRepository`, `AuthService`, `User` |

## Использование зависимостей в роутах

### `FromDishka[T]`

Объявите зависимость через `FromDishka[T]` в type hint параметра. Dishka разрешит и подставит значение до вызова endpoint.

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

`FromDishka[User]` разрешается через provider `current_user`. `FromDishka[User | None]` разрешается через `optional_user`. `FromDishka[AsyncSession]` разрешается через request-scoped session.

### Несколько зависимостей

Один endpoint может запрашивать любое количество зависимостей:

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

Обычные параметры FastAPI (`data: TonProofRequest`, `response: Response`) сосуществуют с `FromDishka`-параметрами. Dishka обрабатывает только параметры с аннотацией `FromDishka`.

## Route-классы

### `DishkaRoute`

Базовый route-класс, который автоматически вызывает `inject()` для каждого endpoint. Ручной декоратор на каждый endpoint не нужен.

```python
# src/core/di.py
class DishkaRoute(APIRoute):
    """APIRoute subclass that automatically applies inject() to endpoints."""

    def __init__(self, path, endpoint, **kwargs):
        endpoint = inject(endpoint)
        super().__init__(path, endpoint, **kwargs)
```

### `AuthAwareDishkaRoute`

Расширяет `DishkaRoute` автоматическими OpenAPI security-маркерами. Анализирует hint `FromDishka[User]` / `FromDishka[User | None]` и проставляет нужную схему безопасности.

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

Все модульные роутеры используют `AuthAwareDishkaRoute`:

```python
# src/modules/characters/routers.py
router = APIRouter(prefix="/characters", tags=["characters"], route_class=AuthAwareDishkaRoute)
```

`v1_router` в `src/core/api/routers.py` тоже использует его как route-класс по умолчанию.

### Классификация авторизации

| Hint в endpoint | Auth level | Поведение в OpenAPI |
|---|---|---|
| `FromDishka[User]` | `required` | Иконка замка, 401 без токена |
| `FromDishka[User | None]` | `optional` | Иконка замка (необязательно), работает без токена |
| Нет зависимости `User` | `public` | Без иконки замка |

## Тестирование с DI

### Интеграционные тесты: подмена Provider

Интеграционные тесты заменяют сессию БД на тестовую, обёрнутую в откатываемую транзакцию.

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

Фикстура `test_app` собирает новый контейнер с override-провайдером в конце списка. Dishka использует принцип "последний зарегистрированный побеждает" для дублирующихся типов.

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

Фикстура `api_client` оборачивает тестовое приложение в `httpx.AsyncClient`:

```python
# tests/conftest.py
@pytest.fixture
async def api_client(test_app: FastAPI) -> AsyncGenerator[AsyncClient]:
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://0.0.0.0/") as client:
        yield client
```

### Unit-тесты: FakeSessionMaker

Unit-тесты, которые конструируют сервисы напрямую, используют `FakeSessionMaker` вместо реального подключения к БД.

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

`FakeSessionMaker` реализует тот же интерфейс async context manager, что и `AsyncSessionMaker` (`src/db/session.py`). Передавайте его всюду, где ожидается session maker.

### Сводка по стратегии тестирования

| Тип теста | Подход к DI | Источник session |
|---|---|---|
| Интеграционный (`api_client`) | `_TestSessionProvider` подменяет контейнер | Savepoint на общем connection |
| Unit (прямой вызов сервисов) | Без контейнера, ручная сборка | `FakeSessionMaker` или mock |

## Добавление нового Provider

1. Создайте файл `providers.py` в директории модуля.
2. Определите подкласс `Provider` с методами, декорированными `@provide`.
3. Зарегистрируйте его в `src/core/asgi.py` внутри `make_async_container(...)`.
4. Если новый provider вводит REQUEST-scoped тип, используемый в тестах, добавьте override в `_TestSessionProvider` или создайте аналогичный тестовый provider в `tests/conftest.py`.

## See Also

- [Architecture Overview](../../../architecture/overview.md) -- request lifecycle, tech stack
- [Transactions and Sessions](../../../architecture/transactions-and-sessions.md) -- session lifecycle, commit boundaries
- [Testing Strategy](../../../architecture/testing.md) -- fixture hierarchy, mock patterns
- [Local Development Setup](../getting-started/setup.md) -- environment setup, running tests
