# Module Pattern

Каждая фича живет в отдельном модуле в `src/modules/<name>/`. Модуль состоит из пяти слоев -- models, DTOs, repositories, services, routers -- и каждый слой отвечает за одну задачу. Этот документ описывает слои с реальным кодом и правила коммуникации между модулями.

## Пять слоев

| Слой | Файл | Ответственность |
|------|------|-----------------|
| Models | `models.py` | SQLAlchemy-таблицы, связи, ограничения |
| DTOs | `dto.py` | Pydantic-схемы для ввода, вывода и частичных обновлений |
| Repositories | `repositories.py` | Запросы к базе и персистенция |
| Services | `services.py` | Бизнес-логика, валидация, оркестрация |
| Routers | `routers.py` | HTTP-эндпоинты, авторизация, commit сессии |

Данные идут строго вниз: routers вызывают services, services вызывают repositories, repositories работают с models и возвращают DTOs.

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

Models наследуются от `SAModel` из `src/db/base.py`. У каждой модели UUID primary key и колонки с таймстемпами. Связи используют `lazy="noload"`, чтобы избежать неявных SQL-запросов.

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

Три варианта DTO на сущность: `CreateDTO` для входных данных, `ReadDTO` для полного вывода, `UpdateDTO` со всеми полями optional для частичных обновлений. Все DTO наследуются от `BaseDTO` из `src/core/types/dto.py`. Там установлен `from_attributes=True`, поэтому Pydantic может читать экземпляры SQLAlchemy-моделей напрямую.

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

`BaseRepository` (из `src/core/types/repositories.py`) предоставляет `save`, `get_by_id`, `get_by_id_or_raise`, `get_all`, `get_paginated` и `delete`. Нужно задать три атрибута класса и добавить доменные запросы как методы.

Repositories вызывают `flush()`, никогда `commit()`. Commit выполняет router.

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
    # ... создаем сущность, сохраняем, начисляем стартовую валюту ...
    return result
```

Services принимают `AsyncSession` первым аргументом. Они создают repositories, проводят валидацию и бросают кастомные исключения из `src/core/exceptions.py` (`NotFoundError`, `ConflictError`, `ValidationError`). Services никогда не вызывают `session.commit()`.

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

Router -- единственный слой, который вызывает `await session.commit()`. Зависимости (`User`, `AsyncSession`) инжектируются через Dishka. List-эндпоинты возвращают `PaginatedResponse` с query-параметрами `limit`/`offset`.

## Router Registration

```python
# src/core/api/routers.py

from src.modules.characters.routers import router as characters_router

v1_router = APIRouter(prefix="/v1", route_class=AuthAwareDishkaRoute)
v1_router.include_router(characters_router)
```

Каждый модуль экспортирует `router` из своего `routers.py` (или `__init__.py`). `v1_router` в `src/core/api/routers.py` подключает все модульные роутеры. Все эндпоинты оказываются под префиксом `/v1/`.

## Simple vs Complex Module

### Simple Module

Большинство модулей используют плоскую структуру. Один файл на слой.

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

Когда `services.py` вырастает за 300-400 строк, его разбивают в директорию `services/`.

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

То же самое относится к routers при необходимости. `__init__.py` реэкспортирует router, поэтому регистрация в `routers.py` не меняется.

```python
# src/modules/breeding/__init__.py

from src.modules.breeding.routers import breeding_router as router

__all__ = ("router",)
```

## Inter-Module Communication

Три паттерна определяют, как модули общаются друг с другом. Зависимости идут строго вниз по четырем уровням (см. `docs/architecture/modules.md`).

### Pattern 1: Direct Service Call

Route handler создает сервисы из нескольких модулей. Все сервисы разделяют одну `AsyncSession`.

```python
# src/modules/characters/services.py (упрощенно)

async def create_character(session: AsyncSession, user_id: uuid.UUID, data: PlayerCharacterCreateDTO):
    character_repo = PlayerCharacterRepository(session)
    # ... создаем персонажа ...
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

Прямые вызовы используются, когда есть единственный вызывающий и операции должны быть атомарными.

### Pattern 2: Event Bus

Слабо связанные уведомления для событий с несколькими независимыми обработчиками. Handlers работают в той же транзакции.

```python
# Отправка события
await event_bus.emit(
    BattleCompleted(
        battle_id=...,
        winner_character_id=...,
        loser_character_id=...,
        battle_type="pvp",
    ),
    session,
)

# Handler (регистрируется при старте в src/core/events/registry.py)
async def handle_quest_creature_captured(event: CreatureCaptured, session: AsyncSession) -> None:
    trigger_service = QuestTriggerService(session)
    await trigger_service.process_event(
        event_type="creature_capture",
        character_id=event.character_id,
        conditions={"species_id": str(event.species_id)},
    )
```

Events используются, когда на одно действие реагируют несколько модулей (завершение боя запускает прогресс квеста, награду валютой и обновление турнира).

### Pattern 3: Protocol Types

Когда сервису нужно лишь несколько полей из модели другого модуля, определяется `Protocol` в потребляющем модуле.

```python
# В модуле breeding
from typing import Protocol

class HasEggGroups(Protocol):
    egg_groups: list[str]

class HasGender(Protocol):
    gender: str | None

def check_compatibility(creature_a: HasEggGroups & HasGender, creature_b: HasEggGroups & HasGender) -> bool:
    ...
```

Это избавляет от полной import-зависимости. Функция принимает любой объект, удовлетворяющий протоколу.

### Decision Table

| Сценарий | Паттерн | Причина |
|----------|---------|---------|
| Создание персонажа + стартовая валюта | Direct call | Один вызывающий, последовательные шаги |
| Завершение квеста + выдача наград | Direct call | Должно быть атомарно, один потребитель |
| Завершение боя + квест + валюта + турнир | Event bus | Несколько независимых обработчиков |
| Поимка существа + квест + daily challenge | Event bus | Cross-cutting concern |
| Проверка совместимости для разведения | Protocol types | Нужны только `egg_groups` и `gender` |

### Правила

1. Модули импортируют только из того же или более низкого уровня, никогда вверх
2. Модули Tier 3 никогда не импортируют сервисы друг друга
3. Cross-cutting реакции используют event bus
4. Route handler -- точка композиции: он создает и координирует сервисы

## See Also

- [Module architecture and dependency graph](../../../architecture/modules.md)
- [Event system](../../../architecture/event-system.md)
- [Transaction boundaries](../../../architecture/transactions-and-sessions.md)
- [Base types: BaseDTO, PaginatedResponse](../../../architecture/overview.md)
