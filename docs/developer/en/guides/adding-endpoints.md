# Adding Endpoints

This guide covers adding a new endpoint to an existing module. It follows the data flow from DTO through service logic to the route handler and shows every convention the project enforces.

## Step 1: Define Request and Response DTOs

```python
# src/modules/characters/dto.py

class RenameCharacterDTO(BaseDTO):
    display_name: str = Field(min_length=1, max_length=50)
```

Define DTOs for the endpoint's input and output. If the response uses an existing DTO (like `PlayerCharacterReadDTO`), skip creating a new one. All DTOs extend `BaseDTO` from `src/core/types/dto.py`.

Rules for DTOs:

- Use `Field(...)` for validation constraints (`max_length`, `ge`, `le`)
- `UpdateDTO` fields are all optional (`str | None = None`) for partial updates
- `CreateDTO` fields are required
- `ReadDTO` mirrors the model columns exposed to the client

## Step 2: Add Service Logic

```python
# src/modules/characters/services.py

async def rename_character(
    session: AsyncSession,
    user_id: uuid.UUID,
    data: RenameCharacterDTO,
) -> PlayerCharacterReadDTO:
    repo = PlayerCharacterRepository(session)

    instance = await repo.get_by_user_id(user_id)
    if instance is None:
        msg = "Character not found"
        raise NotFoundError(msg)

    new_name = data.display_name.strip()
    existing = await repo.get_by_display_name(new_name)
    if existing is not None and existing.id != instance.id:
        msg = "Display name already taken"
        raise ConflictError(msg)

    instance.display_name = new_name
    return await repo.save(instance)
```

Services take `AsyncSession` as the first argument. They instantiate repositories, run validation, mutate state, and return DTOs. Three rules apply:

1. Never call `session.commit()` -- the router handles that
2. Raise exceptions from `src/core/exceptions.py` for error cases
3. Assign `msg` to a variable before raising (linter requirement)

### Exception Reference

| Exception | HTTP Status | Use Case |
|-----------|-------------|----------|
| `NotFoundError` | 404 | Entity does not exist |
| `ConflictError` | 409 | Duplicate or conflicting state |
| `ValidationError` | 422 | Business rule violation |
| `ForbiddenError` | 403 | Missing permission |
| `AuthenticationError` | 401 | Invalid or missing token |
| `RateLimitExceededError` | 429 | Too many requests |

## Step 3: Create the Route

```python
# src/modules/characters/routers.py

@router.patch("/me/name")
async def rename_character(
    data: RenameCharacterDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    result = await services.rename_character(session, user.id, data)
    await session.commit()
    return result
```

The route handler connects the HTTP layer to the service. Dependencies (`User`, `AsyncSession`) are injected via `FromDishka[...]`. The handler calls the service, commits, and returns the result.

### Route Handler Rules

- Call `await session.commit()` only for mutating operations (POST, PUT, PATCH, DELETE)
- GET endpoints do not commit
- Return a typed DTO -- FastAPI uses it for response serialization and OpenAPI docs
- The function name becomes the OpenAPI `operationId`

## Step 4: Add Authentication

Authentication is automatic. The `AuthAwareDishkaRoute` class inspects `FromDishka[User]` hints and sets OpenAPI security markers.

```python
# Requires authentication (most endpoints)
async def rename_character(
    user: FromDishka[User],           # Auth required
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    ...

# Optional authentication
async def get_profile(
    user: FromDishka[User | None],    # Auth optional
    session: FromDishka[AsyncSession],
) -> ProfileDTO:
    ...

# Public (no User parameter)
async def health() -> dict:
    ...
```

For permission checks, call `require_permission` from `src/modules/auth/dependencies.py`.

```python
from src.modules.auth.dependencies import require_permission

@router.get("")
async def list_characters(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[PlayerCharacterReadDTO]:
    require_permission(user, "characters.list")
    result = await services.get_characters_paginated(session, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )
```

## Step 5: Add Pagination (List Endpoints)

List endpoints return `PaginatedResponse[T]` with `limit` and `offset` query parameters.

```python
# src/modules/characters/routers.py

@router.get("")
async def list_characters(
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PaginatedResponse[PlayerCharacterReadDTO]:
    require_permission(user, "characters.list")
    result = await services.get_characters_paginated(session, limit=limit, offset=offset)
    return PaginatedResponse.create(
        items=list(result.items),
        total=result.total,
        limit=limit,
        offset=offset,
    )
```

The service calls `repo.get_paginated(limit, offset)` which returns a `PaginatedResult` with `items` and `total`. The router wraps this into `PaginatedResponse.create(...)`, which calculates `has_more` automatically.

```python
# src/modules/characters/services.py

async def get_characters_paginated(
    session: AsyncSession,
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[PlayerCharacterReadDTO]:
    repo = PlayerCharacterRepository(session)
    return await repo.get_paginated(limit=limit, offset=offset)
```

### Response Shape

```json
{
  "items": [...],
  "total": 42,
  "limit": 20,
  "offset": 0,
  "has_more": true
}
```

## Step 6: Handle Errors

Raise custom exceptions in the service layer. The ASGI exception handler converts them to JSON automatically.

```python
# In the service
msg = "Character not found"
raise NotFoundError(msg)
```

```json
// Response: 404
{
  "detail": "Character not found"
}
```

Never catch `AppError` subclasses in the router. Let them propagate to the global handler.

## Step 7: Run Tests

Write a test for the new service function. Tests use the `session` fixture from `tests/conftest.py`.

```python
# tests/unit/modules/characters/test_services.py

async def test_rename_character(session: AsyncSession) -> None:
    user_id = uuid.uuid4()
    await _seed_character(session, user_id=user_id, display_name="OldName")

    data = RenameCharacterDTO(display_name="NewName")
    result = await services.rename_character(session, user_id, data)

    assert result.display_name == "NewName"


async def test_rename_character_conflict(session: AsyncSession) -> None:
    await _seed_character(session, display_name="TakenName")

    user_id = uuid.uuid4()
    await _seed_character(session, user_id=user_id, display_name="MyName")

    data = RenameCharacterDTO(display_name="TakenName")

    with pytest.raises(ConflictError, match="Display name already taken"):
        await services.rename_character(session, user_id, data)
```

Run with `uv run pytest tests/unit/modules/characters/ -v`. Then run the full suite: `make test`.

## Conventions

### URL Prefix and Tags

```python
router = APIRouter(prefix="/characters", tags=["characters"], route_class=AuthAwareDishkaRoute)
```

- Prefix matches the module name (plural)
- Tags match the prefix (used for OpenAPI grouping)
- All endpoints are under `/v1/<prefix>/...`

### HTTP Methods and Status Codes

| Operation | Method | Status Code | Returns |
|-----------|--------|-------------|---------|
| Create | POST | `201 Created` | Created entity DTO |
| Read one | GET | `200 OK` | Entity DTO |
| Read list | GET | `200 OK` | `PaginatedResponse[DTO]` |
| Full update | PUT | `200 OK` | Updated entity DTO |
| Partial update | PATCH | `200 OK` | Updated entity DTO |
| Delete | DELETE | `200 OK` | `DetailResponse` |
| Action | POST | `200 OK` | Result DTO |

```python
@router.post("/me", status_code=status.HTTP_201_CREATED)
async def create_character(...) -> PlayerCharacterReadDTO:
    ...
```

Set `status_code` explicitly only for non-200 responses (typically 201 for creation).

### Path Parameters

```python
@router.get("/{character_id}")
async def get_character_by_id(
    character_id: uuid.UUID,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    require_permission(user, "characters.read")
    return await services.get_character_by_id(session, character_id)
```

Use `uuid.UUID` type hints for ID path parameters. FastAPI validates the format automatically.

### Query Parameters

```python
limit: Annotated[int, Query(ge=1, le=100)] = 20,
offset: Annotated[int, Query(ge=0)] = 0,
```

Use `Annotated[type, Query(...)]` with constraints. Provide sensible defaults.

## Full Example: Rename Creature Endpoint

Putting it all together -- adding a "rename creature" endpoint to the `player_creatures` module.

### 1. DTO

```python
# src/modules/player_creatures/dto.py

class RenameCreatureDTO(BaseDTO):
    nickname: str = Field(min_length=1, max_length=30)
```

### 2. Service

```python
# src/modules/player_creatures/services.py

async def rename_creature(
    session: AsyncSession,
    character_id: uuid.UUID,
    creature_id: uuid.UUID,
    data: RenameCreatureDTO,
) -> PlayerCreatureReadDTO:
    repo = PlayerCreatureRepository(session)
    instance = await repo.get_by_id_or_raise(creature_id, "Creature not found")

    if instance.owner_id != character_id:
        msg = "Not your creature"
        raise ForbiddenError(msg)

    instance.nickname = data.nickname.strip()
    return await repo.save(instance)
```

### 3. Route

```python
# src/modules/player_creatures/routers.py

@router.patch("/{creature_id}/nickname")
async def rename_creature(
    creature_id: uuid.UUID,
    data: RenameCreatureDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCreatureReadDTO:
    character = await get_character_for_user(session, user)
    result = await services.rename_creature(session, character.id, creature_id, data)
    await session.commit()
    return result
```

### 4. Test

```python
# tests/unit/modules/player_creatures/test_services.py

async def test_rename_creature(session: AsyncSession) -> None:
    creature = await _seed_creature(session, nickname="Sparky")

    data = RenameCreatureDTO(nickname="Thunder")
    result = await services.rename_creature(
        session, creature.owner_id, creature.id, data
    )

    assert result.nickname == "Thunder"


async def test_rename_creature_not_owner(session: AsyncSession) -> None:
    creature = await _seed_creature(session, nickname="Sparky")
    other_character_id = uuid.uuid4()

    data = RenameCreatureDTO(nickname="Stolen")

    with pytest.raises(ForbiddenError, match="Not your creature"):
        await services.rename_creature(
            session, other_character_id, creature.id, data
        )
```

## See Also

- [Module pattern](../core-concepts/module-pattern.md) -- five layers and inter-module communication
- [Error handling](../core-concepts/error-handling.md) -- exception hierarchy and response format
- [Authentication](../core-concepts/auth.md) -- auth providers and permission system
- [Request lifecycle](../core-concepts/request-lifecycle.md) -- from request to response
- [Creating a module](./creating-module.md) -- full module from scratch
