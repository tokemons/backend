# Добавление Endpoints

Это руководство описывает добавление нового endpoint в существующий модуль. Оно следует потоку данных от DTO через service-логику к route handler и показывает все конвенции проекта.

## Шаг 1: Определить Request и Response DTOs

```python
# src/modules/characters/dto.py

class RenameCharacterDTO(BaseDTO):
    display_name: str = Field(min_length=1, max_length=50)
```

Определите DTOs для входных и выходных данных endpoint. Если ответ использует существующий DTO (например, `PlayerCharacterReadDTO`), создавать новый не нужно. Все DTOs наследуются от `BaseDTO` из `src/core/types/dto.py`.

Правила для DTOs:

- Используйте `Field(...)` для ограничений валидации (`max_length`, `ge`, `le`)
- Поля `UpdateDTO` -- все optional (`str | None = None`) для частичных обновлений
- Поля `CreateDTO` -- обязательные
- `ReadDTO` отражает колонки модели, доступные клиенту

## Шаг 2: Добавить Service-логику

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

Services принимают `AsyncSession` первым аргументом. Они создают repositories, выполняют валидацию, изменяют состояние и возвращают DTOs. Три правила:

1. Никогда не вызывать `session.commit()` -- это делает router
2. Бросать исключения из `src/core/exceptions.py` для ошибок
3. Присваивать `msg` в переменную перед raise (требование линтера)

### Справочник исключений

| Exception | HTTP Status | Использование |
|-----------|-------------|---------------|
| `NotFoundError` | 404 | Сущность не существует |
| `ConflictError` | 409 | Дубликат или конфликт состояний |
| `ValidationError` | 422 | Нарушение бизнес-правила |
| `ForbiddenError` | 403 | Отсутствие permission |
| `AuthenticationError` | 401 | Невалидный или отсутствующий token |
| `RateLimitExceededError` | 429 | Слишком много запросов |

## Шаг 3: Создать Route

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

Route handler связывает HTTP-слой с service. Зависимости (`User`, `AsyncSession`) инжектируются через `FromDishka[...]`. Handler вызывает service, делает commit и возвращает результат.

### Правила Route Handler

- Вызывать `await session.commit()` только для мутирующих операций (POST, PUT, PATCH, DELETE)
- GET endpoints не делают commit
- Возвращать типизированный DTO -- FastAPI использует его для сериализации и OpenAPI docs
- Имя функции становится `operationId` в OpenAPI

## Шаг 4: Добавить Authentication

Authentication работает автоматически. Класс `AuthAwareDishkaRoute` анализирует хинты `FromDishka[User]` и расставляет security-маркеры в OpenAPI.

```python
# Требует authentication (большинство endpoints)
async def rename_character(
    user: FromDishka[User],           # Auth обязателен
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    ...

# Опциональная authentication
async def get_profile(
    user: FromDishka[User | None],    # Auth опционален
    session: FromDishka[AsyncSession],
) -> ProfileDTO:
    ...

# Публичный (без параметра User)
async def health() -> dict:
    ...
```

Для проверки permissions вызывайте `require_permission` из `src/modules/auth/dependencies.py`.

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

## Шаг 5: Добавить Pagination (List Endpoints)

List endpoints возвращают `PaginatedResponse[T]` с query-параметрами `limit` и `offset`.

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

Service вызывает `repo.get_paginated(limit, offset)`, который возвращает `PaginatedResult` с полями `items` и `total`. Router оборачивает это в `PaginatedResponse.create(...)`, который автоматически рассчитывает `has_more`.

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

### Формат ответа

```json
{
  "items": [...],
  "total": 42,
  "limit": 20,
  "offset": 0,
  "has_more": true
}
```

## Шаг 6: Обработать ошибки

Бросайте кастомные исключения в service-слое. ASGI exception handler конвертирует их в JSON автоматически.

```python
# В service
msg = "Character not found"
raise NotFoundError(msg)
```

```json
// Ответ: 404
{
  "detail": "Character not found"
}
```

Никогда не перехватывайте подклассы `AppError` в router. Пусть они всплывают к глобальному handler.

## Шаг 7: Запустить тесты

Напишите тест для новой service-функции. Тесты используют фикстуру `session` из `tests/conftest.py`.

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

Запуск: `uv run pytest tests/unit/modules/characters/ -v`. Затем полный набор: `make test`.

## Конвенции

### URL Prefix и Tags

```python
router = APIRouter(prefix="/characters", tags=["characters"], route_class=AuthAwareDishkaRoute)
```

- Prefix соответствует имени модуля (множественное число)
- Tags совпадают с prefix (для группировки в OpenAPI)
- Все endpoints находятся по адресу `/v1/<prefix>/...`

### HTTP Methods и Status Codes

| Операция | Method | Status Code | Возвращает |
|----------|--------|-------------|------------|
| Создание | POST | `201 Created` | DTO созданной сущности |
| Чтение одного | GET | `200 OK` | DTO сущности |
| Чтение списка | GET | `200 OK` | `PaginatedResponse[DTO]` |
| Полное обновление | PUT | `200 OK` | DTO обновленной сущности |
| Частичное обновление | PATCH | `200 OK` | DTO обновленной сущности |
| Удаление | DELETE | `200 OK` | `DetailResponse` |
| Действие | POST | `200 OK` | DTO результата |

```python
@router.post("/me", status_code=status.HTTP_201_CREATED)
async def create_character(...) -> PlayerCharacterReadDTO:
    ...
```

Указывайте `status_code` явно только для не-200 ответов (обычно 201 для создания).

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

Используйте тип `uuid.UUID` для ID path parameters. FastAPI автоматически валидирует формат.

### Query Parameters

```python
limit: Annotated[int, Query(ge=1, le=100)] = 20,
offset: Annotated[int, Query(ge=0)] = 0,
```

Используйте `Annotated[type, Query(...)]` с ограничениями. Предоставляйте разумные значения по умолчанию.

## Полный пример: Rename Creature Endpoint

Собираем все вместе -- добавление endpoint "rename creature" в модуль `player_creatures`.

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

### 4. Тест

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

- [Module pattern](../core-concepts/module-pattern.md) -- пять слоев и межмодульная коммуникация
- [Error handling](../core-concepts/error-handling.md) -- иерархия исключений и формат ответа
- [Authentication](../core-concepts/auth.md) -- auth providers и система permissions
- [Request lifecycle](../core-concepts/request-lifecycle.md) -- от запроса до ответа
- [Creating a module](./creating-module.md) -- полный модуль с нуля
