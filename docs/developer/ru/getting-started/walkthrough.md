# Прохождение запроса: POST /v1/characters/me

Этот гайд прослеживает один запрос от прихода по сети до JSON-ответа. Читайте, чтобы понять, как слои Tokemons API взаимодействуют друг с другом.

## Sequence-диаграмма

```mermaid
sequenceDiagram
    participant C as Client
    participant RID as RequestIDMiddleware
    participant RL as RateLimitMiddleware
    participant R as Router
    participant DI as Dishka DI
    participant S as CharacterService
    participant Repo as PlayerCharacterRepository
    participant DB as PostgreSQL

    C->>RID: POST /v1/characters/me
    RID->>RID: Generate/extract X-Request-ID
    RID->>RL: Forward request
    RL->>RL: Check IP limit
    RL->>RL: Extract user_id from JWT
    RL->>RL: Check account limit
    RL->>R: Forward request
    R->>DI: Resolve FromDishka[User]
    DI->>DB: SELECT user by JWT sub
    DI-->>R: User
    R->>DI: Resolve FromDishka[AsyncSession]
    DI-->>R: AsyncSession
    R->>S: create_character(session, user_id, data)
    S->>Repo: get_by_user_id(user_id)
    Repo->>DB: SELECT player_characters
    Repo-->>S: None (no duplicate)
    S->>Repo: get_by_display_name(name)
    Repo->>DB: SELECT player_characters
    Repo-->>S: None (name available)
    S->>Repo: save(character)
    Repo->>DB: INSERT + FLUSH
    Repo-->>S: PlayerCharacterReadDTO
    S-->>R: PlayerCharacterReadDTO
    R->>DB: session.commit()
    R-->>C: 201 Created + JSON
```

## Шаг 1: RequestIDMiddleware

Каждый запрос сначала попадает в `RequestIDMiddleware`. Middleware назначает уникальный trace ID для логов и error response.

```python
# src/core/middleware/request_id.py

class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get(REQUEST_ID_HEADER) or str(uuid.uuid4())
        request.state.request_id = request_id

        with logger.contextualize(request_id=request_id):
            response = await call_next(request)

        response.headers[REQUEST_ID_HEADER] = request_id
        return response
```

Middleware читает `X-Request-ID` из входящего header. Если header отсутствует, генерируется UUID. ID сохраняется в `request.state` и привязывается к loguru context. Каждая строка лога в рамках этого запроса автоматически содержит ID.

Подробнее в [Request Lifecycle](../core-concepts/request-lifecycle.md).

## Шаг 2: RateLimitMiddleware

После назначения request ID запрос проходит через `RateLimitMiddleware` с тремя уровнями throttling.

```python
# src/core/middleware/rate_limit.py

class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        client_ip = self._get_client_ip(request)

        # Level 1: IP rate limit
        ip_result = self.counter.check(f"ip:{client_ip}", self.config.ip_limit, self.config.ip_window)
        if not ip_result.allowed:
            return self._build_429(ip_result, request)

        # Level 2: Account rate limit (JWT decoded without DB)
        user_id = self._extract_user_id(request)
        if user_id is not None:
            account_result = self.counter.check(
                f"account:{user_id}", self.config.account_limit, self.config.account_window
            )
            if not account_result.allowed:
                return self._build_429(account_result, request)

        # Level 3: Endpoint-specific rule
        ...
```

Три bucket проверяются по порядку: IP, account, endpoint. Если любой bucket исчерпан, middleware сразу возвращает `429` с `Retry-After`. Дальнейшая обработка не происходит.

Метод `_extract_user_id` декодирует JWT inline (без обращения к базе). Это делает rate limiting быстрым.

## Шаг 3: Route Matching

FastAPI сопоставляет path и method с handler `create_character`. Router зарегистрирован с `AuthAwareDishkaRoute` как route class.

```python
# src/modules/characters/routers.py

router = APIRouter(prefix="/characters", tags=["characters"], route_class=AuthAwareDishkaRoute)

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

`AuthAwareDishkaRoute` анализирует type hint handler при старте приложения. Обнаружив `FromDishka[User]`, он помечает OpenAPI spec атрибутом `security: [{BearerAuth: []}]`. При обработке запроса Dishka injection разрешает параметры с аннотацией `FromDishka`.

Подробнее в [Module Pattern](../core-concepts/module-pattern.md).

## Шаг 4: Dependency Injection

Dishka разрешает две зависимости для handler: `User` и `AsyncSession`. Обе имеют scope `REQUEST`.

### AsyncSession

```python
# src/modules/auth/providers.py

class RequestProvider(Provider):
    @provide(scope=Scope.REQUEST)
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with AsyncSessionMaker() as session:
            yield session
```

`AsyncSessionMaker` создает session с `autoflush=False` и `autocommit=False`. Session живет на протяжении запроса. При выходе SQLAlchemy закрывает ее автоматически.

### User

```python
# src/modules/auth/providers.py

class RequestProvider(Provider):
    @provide(scope=Scope.REQUEST)
    async def current_user(
        self,
        request: Request,
        session: AsyncSession,
        jwt_service: JWTService,
    ) -> User:
        return await resolve_current_user(request, session, jwt_service)
```

Provider делегирует вызов функции `resolve_current_user`, которая извлекает JWT, валидирует его и загружает user из базы.

```python
# src/modules/auth/dependencies.py

async def resolve_current_user(request, session, jwt_service) -> User:
    token = _extract_token(request)
    if token is None:
        raise AuthenticationError("No authentication token provided")

    payload = jwt_service.validate_token(token, expected_type="access")
    user_repo = UserRepository(session)
    user = await user_repo.get_by_id(uuid.UUID(payload["sub"]))
    if user is None:
        raise AuthenticationError("User not found")
    return user
```

Token читается сначала из cookie `access_token`, затем из header `Authorization: Bearer ...`. Если token отсутствует или невалиден, выбрасывается `AuthenticationError` (HTTP 401) до выполнения handler.

Подробнее в [Dependency Injection](../core-concepts/dependency-injection.md) и [Auth](../core-concepts/auth.md).

## Шаг 5: Валидация request body

FastAPI валидирует JSON body по схеме `PlayerCharacterCreateDTO` до запуска handler.

```python
# src/modules/characters/dto.py

class PlayerCharacterCreateDTO(BaseDTO):
    display_name: str = Field(max_length=50)
```

`BaseDTO` наследует Pydantic `BaseModel` с `from_attributes=True`. Если body отсутствует или `display_name` превышает 50 символов, FastAPI выбрасывает `RequestValidationError`. Глобальный handler преобразует его в 422 response с `request_id`.

Подробнее в [Error Handling](../core-concepts/error-handling.md).

## Шаг 6: Service Logic

Handler делегирует всю бизнес-логику в `services.create_character`.

```python
# src/modules/characters/services.py

async def create_character(
    session: AsyncSession, user_id: uuid.UUID, data: PlayerCharacterCreateDTO
) -> PlayerCharacterReadDTO:
    character_repo = PlayerCharacterRepository(session)
    map_repo = MapRepository(session)

    # 1. Check duplicate character
    existing = await character_repo.get_by_user_id(user_id)
    if existing is not None:
        raise ConflictError("User already has a character")

    # 2. Validate and normalize display name
    display_name = data.display_name.strip()
    if not display_name:
        display_name = f"Player_{str(user_id)[:8]}"

    existing_name = await character_repo.get_by_display_name(display_name)
    if existing_name is not None:
        raise ConflictError("Display name already taken")

    # 3. Resolve starting map and spawn position
    default_map = await map_repo.get_default()
    current_map_id = default_map.id if default_map else None
    spawn_x = default_map.default_spawn_x if default_map else 0
    spawn_y = default_map.default_spawn_y if default_map else 0

    # 4. Create and persist
    character = PlayerCharacter(
        user_id=user_id,
        display_name=display_name,
        current_map_id=current_map_id,
        x=spawn_x,
        y=spawn_y,
    )
    result = await character_repo.save(character)

    # 5. Grant starting currency
    await currency_credit(session, CurrencyOperationDTO(
        character_id=result.id, currency_code="GOLD",
        amount=settings.economy.starting_gold, reason="CHARACTER_CREATION",
    ))
    await currency_credit(session, CurrencyOperationDTO(
        character_id=result.id, currency_code="TOKECOIN",
        amount=settings.economy.starting_tokecoin, reason="CHARACTER_CREATION",
    ))

    return result
```

Ключевые правила, которые здесь соблюдаются:

- **Один character на user.** Дубликат вызывает `ConflictError` (409).
- **Уникальный display name.** Аналогичная проверка и ошибка.
- **Service никогда не делает commit.** Функция заканчивается `return`, а не `commit()`.

## Шаг 7: Repository и Flush

`PlayerCharacterRepository` наследует generic `BaseRepository`. Метод `save` добавляет model в session и выполняет flush.

```python
# src/core/types/repositories.py

class BaseRepository[MT, CDT, RDT]:
    async def save(self, data: MT | CDT) -> RDT:
        self._session.add(data)
        await self._session.flush()
        await self._session.refresh(data)
        return self._read_dto.model_validate(data)
```

`flush()` отправляет `INSERT` в PostgreSQL и заполняет server-generated поля (`id`, `created_at`, `updated_at`). Транзакция остается открытой. Если что-то упадет позже, session откатится и ничего не сохранится.

Repository также предоставляет кастомные запросы для этого модуля:

```python
# src/modules/characters/repositories.py

class PlayerCharacterRepository(
    BaseRepository[PlayerCharacter, PlayerCharacterCreateDTO, PlayerCharacterReadDTO],
):
    _model = PlayerCharacter
    _read_dto = PlayerCharacterReadDTO

    async def get_by_user_id(self, user_id: uuid.UUID) -> PlayerCharacter | None:
        query = select(PlayerCharacter).where(PlayerCharacter.user_id == user_id)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()
```

Подробнее в [Database](../core-concepts/database.md).

## Шаг 8: Commit в Router

В handler вызов `session.commit()` происходит после успешного возврата из service.

```python
# src/modules/characters/routers.py

result = await services.create_character(session, user.id, data)
await session.commit()
return result
```

Это конвенция проекта: **один commit на запрос, в router.** Service может вызывать несколько repository и cross-module функций. Все записи остаются в одной транзакции. Если service выбрасывает exception, commit пропускается, и SQLAlchemy откатывает транзакцию при закрытии session.

## Шаг 9: Response Serialization

Handler возвращает `PlayerCharacterReadDTO`. FastAPI сериализует его в JSON по schema модели.

```python
# src/modules/characters/dto.py

class PlayerCharacterReadDTO(BaseDTO):
    id: uuid.UUID
    user_id: uuid.UUID
    display_name: str
    current_map_id: uuid.UUID | None
    x: int
    y: int
    direction: Direction
    last_active_at: datetime | None
    created_at: datetime
    updated_at: datetime
```

Response status -- `201 Created` (задан через `status_code=status.HTTP_201_CREATED` в декораторе). Header `X-Request-ID` и `X-RateLimit-*` добавляются middleware stack на обратном пути.

## Сценарии ошибок

| Сценарий | Слой | Exception | HTTP |
|---|---|---|---|
| Нет JWT token | DI (auth) | `AuthenticationError` | 401 |
| IP rate limit исчерпан | `RateLimitMiddleware` | -- (прямой 429) | 429 |
| Невалидный request body | FastAPI validation | `RequestValidationError` | 422 |
| У user уже есть character | Service | `ConflictError` | 409 |
| Display name занят | Service | `ConflictError` | 409 |

Все подклассы `AppError` перехватываются глобальным `app_exception_handler` в `src/core/asgi.py`. Он возвращает единообразную JSON-структуру с полями `error`, `detail` и `request_id`.

## См. также

- [Request Lifecycle](../core-concepts/request-lifecycle.md) -- middleware stack и обработка exception
- [Module Pattern](../core-concepts/module-pattern.md) -- models, dto, repositories, services, routers
- [Dependency Injection](../core-concepts/dependency-injection.md) -- Dishka provider и scope
- [Database](../core-concepts/database.md) -- lifecycle session, flush vs. commit
- [Auth](../core-concepts/auth.md) -- JWT validation, извлечение token
- [Error Handling](../core-concepts/error-handling.md) -- иерархия AppError и глобальные handler
