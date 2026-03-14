# Module Pattern

Every feature lives in its own module under `src/modules/<name>/`. A module follows five layers -- models, DTOs, repositories, services, routers -- each with a single responsibility. This document explains the layers, shows real code, and covers the rules for inter-module communication.

## Five Layers

| Layer | File | Responsibility |
|-------|------|----------------|
| Models | `models.py` | SQLAlchemy tables, relationships, constraints |
| DTOs | `dto.py` | Pydantic schemas for input, output, and partial updates |
| Repositories | `repositories.py` | Database queries and persistence |
| Services | `services.py` | Business logic, validation, orchestration |
| Routers | `routers.py` | HTTP endpoints, auth, session commit |

Data flows strictly downward: routers call services, services call repositories, repositories use models and return DTOs.

### Models

```python
# src/modules/characters/models.py

class PlayerCharacter(SAModel):
    __tablename__ = "player_characters"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"),
        unique=True,
        index=True,
    )
    display_name: Mapped[str] = mapped_column(String(50), unique=True)
    current_map_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("maps.id"),
        index=True,
    )
    x: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    y: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
```

Models extend `SAModel` from `src/db/base.py`. Every model has a UUID primary key and timestamp columns. Relationships use `lazy="noload"` by default to avoid implicit SQL.

### DTOs

```python
# src/modules/characters/dto.py

class PlayerCharacterCreateDTO(BaseDTO):
    display_name: str = Field(max_length=50)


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


class PlayerCharacterUpdateDTO(BaseDTO):
    display_name: str | None = Field(default=None, max_length=50)
    direction: Direction | None = None
```

Three DTO variants per entity: `CreateDTO` for input, `ReadDTO` for full output, `UpdateDTO` with all fields optional for partial updates. All DTOs extend `BaseDTO` from `src/core/types/dto.py`, which sets `from_attributes=True` so Pydantic can read SQLAlchemy model instances directly.

### Repositories

```python
# src/modules/characters/repositories.py

class PlayerCharacterRepository(
    BaseRepository[PlayerCharacter, PlayerCharacterCreateDTO, PlayerCharacterReadDTO],
):
    _model = PlayerCharacter
    _create_dto = PlayerCharacterCreateDTO
    _read_dto = PlayerCharacterReadDTO
    _default_order_by = (PlayerCharacter.created_at,)

    async def get_by_user_id(self, user_id: uuid.UUID) -> PlayerCharacter | None:
        query = select(PlayerCharacter).where(PlayerCharacter.user_id == user_id)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_display_name(self, name: str) -> PlayerCharacter | None:
        query = select(PlayerCharacter).where(PlayerCharacter.display_name == name)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()
```

`BaseRepository` (from `src/core/types/repositories.py`) provides `save`, `get_by_id`, `get_by_id_or_raise`, `get_all`, `get_paginated`, and `delete`. Set the three class attributes and add domain-specific queries as methods.

Repositories call `flush()`, never `commit()`. The router owns the commit.

### Services

```python
# src/modules/characters/services.py

async def create_character(
    session: AsyncSession, user_id: uuid.UUID, data: PlayerCharacterCreateDTO
) -> PlayerCharacterReadDTO:
    character_repo = PlayerCharacterRepository(session)
    map_repo = MapRepository(session)

    existing = await character_repo.get_by_user_id(user_id)
    if existing is not None:
        msg = "User already has a character"
        raise ConflictError(msg)

    display_name = data.display_name.strip()
    if not display_name:
        display_name = f"Player_{str(user_id)[:8]}"

    existing_name = await character_repo.get_by_display_name(display_name)
    if existing_name is not None:
        msg = "Display name already taken"
        raise ConflictError(msg)

    default_map = await map_repo.get_default()
    # ... build entity, save, grant starting currency ...
    return result
```

Services receive an `AsyncSession` as the first argument. They instantiate repositories, run validation, and raise custom exceptions from `src/core/exceptions.py` (`NotFoundError`, `ConflictError`, `ValidationError`). Services never call `session.commit()`.

### Routers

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

The router is the only layer that calls `await session.commit()`. Dependencies (`User`, `AsyncSession`) are injected via Dishka. List endpoints return `PaginatedResponse` with `limit`/`offset` query params.

## Router Registration

```python
# src/core/api/routers.py

from src.modules.characters.routers import router as characters_router

v1_router = APIRouter(prefix="/v1", route_class=AuthAwareDishkaRoute)
v1_router.include_router(characters_router)
```

Every module exports a `router` from its `routers.py` (or `__init__.py`). The `v1_router` in `src/core/api/routers.py` includes all module routers. All endpoints end up under the `/v1/` prefix.

## Simple vs Complex Module

### Simple Module

Most modules use flat files. One file per layer.

```
src/modules/characters/
├── __init__.py
├── constants.py
├── models.py
├── dto.py
├── repositories.py
├── services.py
└── routers.py
```

### Complex Module

When a single `services.py` grows beyond 300-400 lines, split into a `services/` directory.

```
src/modules/battles/
├── __init__.py
├── constants.py
├── models.py
├── dto.py
├── repositories.py
├── services/
│   ├── __init__.py
│   ├── battle_service.py
│   ├── creature_loader.py
│   ├── session_manager.py
│   └── turn_timer.py
├── routers/
├── engine/
└── ws_handler.py
```

The same split applies to routers if needed. The `__init__.py` re-exports the router so registration in `routers.py` stays unchanged.

```python
# src/modules/breeding/__init__.py

from src.modules.breeding.routers import breeding_router as router

__all__ = ("router",)
```

## Inter-Module Communication

Three patterns govern how modules talk to each other. Dependencies flow strictly downward through the four tiers (see `docs/architecture/modules.md`).

### Pattern 1: Direct Service Call

The route handler instantiates services from multiple modules. All services share the same `AsyncSession`.

```python
# src/modules/characters/services.py (simplified)

async def create_character(session: AsyncSession, user_id: uuid.UUID, data: PlayerCharacterCreateDTO):
    character_repo = PlayerCharacterRepository(session)
    # ... create character ...
    result = await character_repo.save(character)

    from src.modules.currency.services import credit as currency_credit

    await currency_credit(
        session,
        CurrencyOperationDTO(
            character_id=result.id,
            currency_code="GOLD",
            amount=settings.economy.starting_gold,
            reason="CHARACTER_CREATION",
        ),
    )
    return result
```

Use direct calls when there is a single caller and the operations must be atomic.

### Pattern 2: Event Bus

Decoupled notification for events with multiple independent listeners. Handlers run in the same transaction.

```python
# Emitting
await event_bus.emit(
    BattleCompleted(
        battle_id=...,
        winner_character_id=...,
        loser_character_id=...,
        battle_type="pvp",
    ),
    session,
)

# Handler (registered at startup in src/core/events/registry.py)
async def handle_quest_creature_captured(event: CreatureCaptured, session: AsyncSession) -> None:
    trigger_service = QuestTriggerService(session)
    await trigger_service.process_event(
        event_type="creature_capture",
        character_id=event.character_id,
        conditions={"species_id": str(event.species_id)},
    )
```

Use events when multiple modules react to the same action (battle completed triggers quest progress, currency reward, and tournament update).

### Pattern 3: Protocol Types

When a service needs only a few fields from another module's model, define a `Protocol` in the consuming module.

```python
# In breeding module
from typing import Protocol

class HasEggGroups(Protocol):
    egg_groups: list[str]

class HasGender(Protocol):
    gender: str | None

def check_compatibility(creature_a: HasEggGroups & HasGender, creature_b: HasEggGroups & HasGender) -> bool:
    ...
```

This avoids a full import dependency. The function accepts any object that satisfies the protocol.

### Decision Table

| Scenario | Pattern | Reason |
|----------|---------|--------|
| Character creation + starting currency | Direct call | Single caller, sequential steps |
| Quest completion + grant rewards | Direct call | Must be atomic, one consumer |
| Battle completed + quest + currency + tournament | Event bus | Multiple independent listeners |
| Creature captured + quest + daily challenge | Event bus | Cross-cutting concern |
| Breeding compatibility check | Protocol types | Needs only `egg_groups` and `gender` |

### Rules

1. Modules import only from the same or lower tier, never upward
2. Tier 3 modules never import each other's services
3. Cross-cutting reactions use the event bus
4. The route handler is the composition root -- it instantiates and coordinates services

## See Also

- [Module architecture and dependency graph](../../../architecture/modules.md)
- [Event system](../../../architecture/event-system.md)
- [Transaction boundaries](../../../architecture/transactions-and-sessions.md)
- [Base types: BaseDTO, PaginatedResponse](../../../architecture/overview.md)
