# Request Walkthrough: POST /v1/characters/me

This guide traces a single request from network arrival to JSON response. Follow along to understand how every layer of the Tokemons API cooperates.

## Sequence Diagram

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

## Step 1: RequestIDMiddleware

Every request first hits `RequestIDMiddleware`. It assigns a unique trace ID used in logs and error responses.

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

The middleware reads `X-Request-ID` from the incoming header. If absent, it generates a UUID. The ID is stored in `request.state` and bound to the loguru context. Every log line emitted during this request automatically includes the ID.

See [Request Lifecycle](../core-concepts/request-lifecycle.md) for the full middleware stack order.

## Step 2: RateLimitMiddleware

After the request ID is set, `RateLimitMiddleware` applies three levels of throttling.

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

Three buckets are checked in order: IP, account, endpoint. If any bucket is exhausted, the middleware returns `429` with `Retry-After` immediately. No downstream processing happens.

The `_extract_user_id` method decodes the JWT inline (no database call). This keeps rate limiting fast.

## Step 3: Route Matching

FastAPI matches the path and method to the `create_character` handler. The router is registered with `AuthAwareDishkaRoute` as its route class.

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

`AuthAwareDishkaRoute` inspects the handler's type hints at startup. It detects `FromDishka[User]` and marks the OpenAPI spec with `security: [{BearerAuth: []}]`. At request time, it triggers Dishka injection for parameters annotated with `FromDishka`.

See [Module Pattern](../core-concepts/module-pattern.md) for the router registration conventions.

## Step 4: Dependency Injection

Dishka resolves two dependencies for the handler: `User` and `AsyncSession`. Both are `REQUEST`-scoped.

### AsyncSession

```python
# src/modules/auth/providers.py

class RequestProvider(Provider):
    @provide(scope=Scope.REQUEST)
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with AsyncSessionMaker() as session:
            yield session
```

`AsyncSessionMaker` creates a session with `autoflush=False` and `autocommit=False`. The session lives for the duration of the request. On exit, SQLAlchemy closes it automatically.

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

The provider delegates to `resolve_current_user`, which extracts the JWT, validates it, and loads the user from the database.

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

The token is read from the `access_token` cookie first, then from the `Authorization: Bearer ...` header. If absent or invalid, `AuthenticationError` (HTTP 401) is raised before the handler executes.

See [Dependency Injection](../core-concepts/dependency-injection.md) and [Auth](../core-concepts/auth.md) for deeper coverage.

## Step 5: Request Body Validation

FastAPI validates the JSON body against `PlayerCharacterCreateDTO` before the handler runs.

```python
# src/modules/characters/dto.py

class PlayerCharacterCreateDTO(BaseDTO):
    display_name: str = Field(max_length=50)
```

`BaseDTO` extends Pydantic's `BaseModel` with `from_attributes=True`. If the body is missing or `display_name` exceeds 50 characters, FastAPI raises `RequestValidationError`. The global handler converts it to a 422 response with the `request_id`.

See [Error Handling](../core-concepts/error-handling.md) for the full exception hierarchy.

## Step 6: Service Logic

The handler delegates all business logic to `services.create_character`.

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

Key rules enforced here:

- **One character per user.** A duplicate triggers `ConflictError` (409).
- **Unique display name.** Same check, same error.
- **Services never commit.** The function ends with a `return`, not a `commit()`.

## Step 7: Repository and Flush

`PlayerCharacterRepository` extends the generic `BaseRepository`. The `save` method adds the model to the session and flushes.

```python
# src/core/types/repositories.py

class BaseRepository[MT, CDT, RDT]:
    async def save(self, data: MT | CDT) -> RDT:
        self._session.add(data)
        await self._session.flush()
        await self._session.refresh(data)
        return self._read_dto.model_validate(data)
```

`flush()` sends the `INSERT` to PostgreSQL and populates server-generated fields (`id`, `created_at`, `updated_at`). The transaction is still open. If anything fails later, the session rolls back and nothing is persisted.

The repository also provides custom queries for this module:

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

See [Database](../core-concepts/database.md) for session lifecycle and flush vs. commit semantics.

## Step 8: Commit in the Router

Back in the handler, `session.commit()` is called after the service returns successfully.

```python
# src/modules/characters/routers.py

result = await services.create_character(session, user.id, data)
await session.commit()
return result
```

This is a project-wide convention: **one commit per request, in the router.** The service may call multiple repositories and cross-module functions. All writes stay in a single transaction. If any service raises, the exception propagates, the commit is skipped, and SQLAlchemy rolls back on session close.

## Step 9: Response Serialization

The handler returns `PlayerCharacterReadDTO`. FastAPI serializes it to JSON using the model's schema.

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

The response status is `201 Created` (set via `status_code=status.HTTP_201_CREATED` on the decorator). The `X-Request-ID` and `X-RateLimit-*` headers are added by the middleware stack on the way out.

## Error Scenarios

| Scenario | Layer | Exception | HTTP |
|---|---|---|---|
| No JWT token | DI (auth) | `AuthenticationError` | 401 |
| IP rate limit exceeded | `RateLimitMiddleware` | -- (direct 429) | 429 |
| Invalid request body | FastAPI validation | `RequestValidationError` | 422 |
| User already has a character | Service | `ConflictError` | 409 |
| Display name taken | Service | `ConflictError` | 409 |

All `AppError` subclasses are caught by the global `app_exception_handler` in `src/core/asgi.py`. It returns a consistent JSON structure with `error`, `detail`, and `request_id`.

## See Also

- [Request Lifecycle](../core-concepts/request-lifecycle.md) -- middleware stack and exception handling
- [Module Pattern](../core-concepts/module-pattern.md) -- models, dto, repositories, services, routers
- [Dependency Injection](../core-concepts/dependency-injection.md) -- Dishka providers and scopes
- [Database](../core-concepts/database.md) -- session lifecycle, flush vs. commit
- [Auth](../core-concepts/auth.md) -- JWT validation, token extraction
- [Error Handling](../core-concepts/error-handling.md) -- AppError hierarchy and global handlers
