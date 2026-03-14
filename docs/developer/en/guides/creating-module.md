# Creating a Module

New features live in self-contained modules under `src/modules/<name>/`. This guide walks through creating one from scratch in ten steps, using the `characters` module as the reference. Follow the steps in order -- each builds on the previous.

## Step 1: Create the Directory

```
mkdir src/modules/rewards
touch src/modules/rewards/__init__.py
```

Every module gets its own directory with an `__init__.py`. The directory name is lowercase, plural, and matches the domain concept.

```
src/modules/rewards/
└── __init__.py
```

## Step 2: Define Models

```python
# src/modules/rewards/models.py

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from src.db.base import SAModel


class Reward(SAModel):
    __tablename__ = "rewards"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_characters.id"),
        index=True,
    )
    reward_type: Mapped[str] = mapped_column(String(50))
    amount: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
```

Models extend `SAModel` from `src/db/base.py`. Every model needs a UUID primary key, `created_at`, and `updated_at`. Foreign keys reference table names, not Python classes. Relationships use `lazy="noload"` to prevent implicit queries.

Here is the real model from the `characters` module for reference.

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

    user: Mapped["User"] = relationship(
        foreign_keys=[user_id],
        lazy="noload",
    )
```

## Step 3: Generate a Migration

```bash
uv run alembic revision --autogenerate -m "add rewards table"
```

Alembic detects the new model and creates a migration file in `alembic/versions/`. Review the generated file before applying.

```bash
uv run alembic upgrade head
```

Run `make db` to apply and verify. Never apply migrations to production without explicit approval.

## Step 4: Create DTOs

```python
# src/modules/rewards/dto.py

import uuid
from datetime import datetime

from pydantic import Field

from src.core.types.dto import BaseDTO


class RewardCreateDTO(BaseDTO):
    character_id: uuid.UUID
    reward_type: str = Field(max_length=50)
    amount: int = Field(ge=0)


class RewardReadDTO(BaseDTO):
    id: uuid.UUID
    character_id: uuid.UUID
    reward_type: str
    amount: int
    created_at: datetime
    updated_at: datetime
```

Three DTO variants per entity is standard: `CreateDTO` for input, `ReadDTO` for output, `UpdateDTO` for partial updates. All extend `BaseDTO` from `src/core/types/dto.py`, which sets `from_attributes=True` for direct SQLAlchemy model conversion.

The real `characters` module uses this pattern.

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

## Step 5: Build the Repository

```python
# src/modules/rewards/repositories.py

from src.core.types.repositories import BaseRepository
from src.modules.rewards.dto import RewardCreateDTO, RewardReadDTO
from src.modules.rewards.models import Reward


class RewardRepository(
    BaseRepository[Reward, RewardCreateDTO, RewardReadDTO],
):
    _model = Reward
    _create_dto = RewardCreateDTO
    _read_dto = RewardReadDTO
    _default_order_by = (Reward.created_at,)
```

`BaseRepository` (from `src/core/types/repositories.py`) gives you `save`, `get_by_id`, `get_by_id_or_raise`, `get_all`, `get_paginated`, and `delete` for free. Set the three class attributes and `_default_order_by`. Add domain-specific queries as methods.

Repositories call `flush()` internally. They never call `commit()`.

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
```

## Step 6: Write Services

```python
# src/modules/rewards/services.py

from typing import TYPE_CHECKING

from src.core.exceptions import NotFoundError
from src.modules.rewards.dto import RewardCreateDTO, RewardReadDTO
from src.modules.rewards.models import Reward
from src.modules.rewards.repositories import RewardRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession
    from src.core.types.repositories import PaginatedResult


async def grant_reward(
    session: "AsyncSession",
    data: RewardCreateDTO,
) -> RewardReadDTO:
    repo = RewardRepository(session)
    reward = Reward(
        character_id=data.character_id,
        reward_type=data.reward_type,
        amount=data.amount,
    )
    return await repo.save(reward)


async def get_reward_by_id(
    session: "AsyncSession",
    reward_id: "uuid.UUID",
) -> RewardReadDTO:
    repo = RewardRepository(session)
    instance = await repo.get_by_id_or_raise(reward_id, "Reward not found")
    return RewardReadDTO.model_validate(instance)
```

Services take `AsyncSession` as the first argument. They instantiate repositories, run business logic, and raise exceptions from `src/core/exceptions.py`. Services never call `session.commit()` -- that happens in the router.

Here is a real service from `characters`.

```python
# src/modules/characters/services.py

async def create_character(
    session: AsyncSession, user_id: uuid.UUID, data: PlayerCharacterCreateDTO
) -> PlayerCharacterReadDTO:
    character_repo = PlayerCharacterRepository(session)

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

    # ... build entity, save, grant starting currency ...
    return result
```

## Step 7: Create Routers

```python
# src/modules/rewards/routers.py

import uuid
from typing import Annotated

from dishka import FromDishka
from fastapi import APIRouter, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.openapi import AuthAwareDishkaRoute
from src.core.types.dto import PaginatedResponse
from src.modules.auth.models import User
from src.modules.rewards import services
from src.modules.rewards.dto import RewardCreateDTO, RewardReadDTO

router = APIRouter(prefix="/rewards", tags=["rewards"], route_class=AuthAwareDishkaRoute)


@router.get("/{reward_id}")
async def get_reward(
    reward_id: uuid.UUID,
    _user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> RewardReadDTO:
    return await services.get_reward_by_id(session, reward_id)
```

The router defines the HTTP interface. Key rules:

- Use `AuthAwareDishkaRoute` as the `route_class` -- it auto-detects auth requirements from `FromDishka[User]` hints
- Inject `User` and `AsyncSession` via `FromDishka[...]`
- Call `await session.commit()` after mutating operations
- Return typed DTOs as the response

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

## Step 8: Register the Router

```python
# src/core/api/routers.py

from src.modules.rewards.routers import router as rewards_router

# ... existing imports and registrations ...

v1_router.include_router(rewards_router)
```

Add two lines: the import and the `include_router` call. All module routers are registered in this single file. The endpoint becomes available at `/v1/rewards/...`.

## Step 9: Write Tests

Create the test directory and a service test file.

```bash
mkdir -p tests/unit/modules/rewards
touch tests/unit/modules/rewards/__init__.py
```

```python
# tests/unit/modules/rewards/test_services.py

import uuid

import pytest

from src.core.exceptions import NotFoundError
from src.modules.rewards import services
from src.modules.rewards.dto import RewardCreateDTO, RewardReadDTO


async def test_grant_reward(session):
    character_id = uuid.uuid4()
    data = RewardCreateDTO(
        character_id=character_id,
        reward_type="GOLD",
        amount=100,
    )
    result = await services.grant_reward(session, data)

    assert isinstance(result, RewardReadDTO)
    assert result.reward_type == "GOLD"
    assert result.amount == 100


async def test_get_reward_not_found(session):
    with pytest.raises(NotFoundError, match="Reward not found"):
        await services.get_reward_by_id(session, uuid.uuid4())
```

Tests receive a `session` fixture from `tests/conftest.py`. Each test runs inside a transaction that rolls back automatically. Run tests with `uv run pytest tests/unit/modules/rewards/ -v`.

## Step 10: Wire Up DI Providers (if needed)

Most modules do not need custom DI providers. Repositories are instantiated directly in services with `RewardRepository(session)`. Dishka handles `AsyncSession` and `User` injection automatically.

Custom providers are needed only when a service requires external clients (HTTP, WebSocket) or config objects that should be shared across requests.

## Checklist

| Step | File | Done? |
|------|------|-------|
| 1. Create directory | `src/modules/<name>/__init__.py` | |
| 2. Define models | `src/modules/<name>/models.py` | |
| 3. Generate migration | `alembic/versions/<hash>_<desc>.py` | |
| 4. Create DTOs | `src/modules/<name>/dto.py` | |
| 5. Build repository | `src/modules/<name>/repositories.py` | |
| 6. Write services | `src/modules/<name>/services.py` | |
| 7. Create routers | `src/modules/<name>/routers.py` | |
| 8. Register router | `src/core/api/routers.py` | |
| 9. Write tests | `tests/unit/modules/<name>/test_services.py` | |
| 10. DI providers | Only if external dependencies exist | |

## Common Mistakes

| Mistake | Fix |
|---------|-----|
| Calling `session.commit()` in a service | Move `commit()` to the router |
| Importing from a higher-tier module | Restructure or use the event bus |
| Forgetting `from_attributes=True` | Extend `BaseDTO`, not raw `BaseModel` |
| Missing `__init__.py` in test directory | `touch tests/unit/modules/<name>/__init__.py` |
| Using `lazy="select"` on relationships | Default to `lazy="noload"` |

## See Also

- [Module pattern](../core-concepts/module-pattern.md) -- five layers explained
- [Database conventions](../core-concepts/database.md) -- naming, indexes, migrations
- [Error handling](../core-concepts/error-handling.md) -- exception hierarchy
- [Dependency injection](../core-concepts/dependency-injection.md) -- Dishka providers
- [Adding endpoints](./adding-endpoints.md) -- step-by-step for new routes
