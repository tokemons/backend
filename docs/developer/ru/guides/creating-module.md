# Создание модуля

Новые фичи живут в самодостаточных модулях в `src/modules/<name>/`. Это руководство проведет через создание модуля с нуля за десять шагов, используя модуль `characters` как образец. Шаги выполняются по порядку -- каждый следующий строится на предыдущем.

## Шаг 1: Создать директорию

```
mkdir src/modules/rewards
touch src/modules/rewards/__init__.py
```

Каждый модуль получает собственную директорию с `__init__.py`. Имя директории -- строчные буквы, множественное число, соответствует доменному понятию.

```
src/modules/rewards/
└── __init__.py
```

## Шаг 2: Определить Models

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

Models наследуются от `SAModel` из `src/db/base.py`. Каждая модель содержит UUID primary key, `created_at` и `updated_at`. Foreign keys ссылаются на имена таблиц, а не на Python-классы. Связи используют `lazy="noload"` для предотвращения неявных запросов.

Реальная модель из модуля `characters` для сравнения.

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

## Шаг 3: Сгенерировать миграцию

```bash
uv run alembic revision --autogenerate -m "add rewards table"
```

Alembic обнаруживает новую модель и создает файл миграции в `alembic/versions/`. Проверьте сгенерированный файл перед применением.

```bash
uv run alembic upgrade head
```

Запустите `make db` для применения и проверки. Никогда не применяйте миграции на production без явного разрешения.

## Шаг 4: Создать DTOs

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

Три варианта DTO на сущность -- стандарт: `CreateDTO` для входных данных, `ReadDTO` для вывода, `UpdateDTO` для частичных обновлений. Все наследуются от `BaseDTO` из `src/core/types/dto.py`, который устанавливает `from_attributes=True` для прямой конвертации SQLAlchemy-моделей.

Реальный модуль `characters` использует этот паттерн.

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

## Шаг 5: Написать Repository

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

`BaseRepository` (из `src/core/types/repositories.py`) предоставляет `save`, `get_by_id`, `get_by_id_or_raise`, `get_all`, `get_paginated` и `delete` из коробки. Задайте три атрибута класса и `_default_order_by`. Доменные запросы добавляйте как методы.

Repositories вызывают `flush()` внутри себя. Они никогда не вызывают `commit()`.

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

## Шаг 6: Написать Services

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

Services принимают `AsyncSession` первым аргументом. Они создают repositories, выполняют бизнес-логику и бросают исключения из `src/core/exceptions.py`. Services никогда не вызывают `session.commit()` -- это делает router.

Реальный service из `characters`.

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

    # ... создаем сущность, сохраняем, начисляем стартовую валюту ...
    return result
```

## Шаг 7: Создать Routers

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

Router определяет HTTP-интерфейс. Основные правила:

- Используйте `AuthAwareDishkaRoute` как `route_class` -- он автоматически определяет требования к auth по хинтам `FromDishka[User]`
- Инжектируйте `User` и `AsyncSession` через `FromDishka[...]`
- Вызывайте `await session.commit()` после мутирующих операций
- Возвращайте типизированные DTOs как ответ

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

## Шаг 8: Зарегистрировать Router

```python
# src/core/api/routers.py

from src.modules.rewards.routers import router as rewards_router

# ... существующие импорты и регистрации ...

v1_router.include_router(rewards_router)
```

Добавьте две строки: import и вызов `include_router`. Все модульные роутеры регистрируются в этом единственном файле. Endpoint становится доступен по адресу `/v1/rewards/...`.

## Шаг 9: Написать тесты

Создайте директорию для тестов и файл с тестами сервисов.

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

Тесты получают фикстуру `session` из `tests/conftest.py`. Каждый тест выполняется внутри транзакции, которая автоматически откатывается. Запуск: `uv run pytest tests/unit/modules/rewards/ -v`.

## Шаг 10: Настроить DI Providers (при необходимости)

Большинству модулей кастомные DI providers не нужны. Repositories создаются напрямую в services вызовом `RewardRepository(session)`. Dishka автоматически обрабатывает инъекцию `AsyncSession` и `User`.

Кастомные providers нужны только когда сервис требует внешних клиентов (HTTP, WebSocket) или конфигурационных объектов, которые должны быть общими для всех запросов.

## Чеклист

| Шаг | Файл | Готово? |
|-----|------|---------|
| 1. Создать директорию | `src/modules/<name>/__init__.py` | |
| 2. Определить models | `src/modules/<name>/models.py` | |
| 3. Сгенерировать миграцию | `alembic/versions/<hash>_<desc>.py` | |
| 4. Создать DTOs | `src/modules/<name>/dto.py` | |
| 5. Написать repository | `src/modules/<name>/repositories.py` | |
| 6. Написать services | `src/modules/<name>/services.py` | |
| 7. Создать routers | `src/modules/<name>/routers.py` | |
| 8. Зарегистрировать router | `src/core/api/routers.py` | |
| 9. Написать тесты | `tests/unit/modules/<name>/test_services.py` | |
| 10. DI providers | Только при наличии внешних зависимостей | |

## Частые ошибки

| Ошибка | Исправление |
|--------|-------------|
| Вызов `session.commit()` в service | Перенести `commit()` в router |
| Импорт из модуля более высокого уровня | Реструктурировать или использовать event bus |
| Отсутствие `from_attributes=True` | Наследовать от `BaseDTO`, а не от `BaseModel` |
| Нет `__init__.py` в директории тестов | `touch tests/unit/modules/<name>/__init__.py` |
| Использование `lazy="select"` для связей | По умолчанию `lazy="noload"` |

## See Also

- [Module pattern](../core-concepts/module-pattern.md) -- пять слоев с объяснением
- [Database](../core-concepts/database.md) -- именование, индексы, миграции
- [Error handling](../core-concepts/error-handling.md) -- иерархия исключений
- [Dependency injection](../core-concepts/dependency-injection.md) -- Dishka providers
- [Adding endpoints](./adding-endpoints.md) -- пошаговое добавление endpoint
