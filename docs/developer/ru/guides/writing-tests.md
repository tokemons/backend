# Написание тестов

Каждый модуль в Tokemons API покрывается unit- и integration-тестами. В этом руководстве описаны структура тестов, fixtures, соглашения и паттерны, необходимые для написания надежных тестов.

## Структура тестов

```
tests/
├── conftest.py                    # Общие fixtures (session, api_client, test_app)
├── mimic/
│   └── session.py                 # FakeSessionMaker для unit-тестов
├── unit/                          # Изолированные тесты логики (без реальной БД)
│   └── modules/
│       ├── auth/
│       │   ├── conftest.py        # Fixtures для auth
│       │   ├── test_services.py
│       │   ├── test_repositories.py
│       │   └── ...
│       ├── characters/
│       ├── currency/
│       ├── battles/
│       └── ...
├── integration/                   # Полный цикл запросов (реальная БД)
│   ├── conftest.py                # Fixtures для integration-тестов
│   ├── test_characters.py
│   ├── test_currency.py
│   ├── test_battles.py
│   └── ...
└── benchmark/                     # Тесты производительности
```

## Запуск тестов

```bash
# Все тесты
uv run pytest

# По категории
uv run pytest -k unit -v
uv run pytest -k integration -v
uv run pytest -k "not benchmark" -v

# По модулю
uv run pytest tests/unit/modules/battles/ -v
uv run pytest tests/unit/modules/currency/test_services.py -v

# Один тест по имени
uv run pytest -k "test_credit_creates_account" -v

# Параллельный запуск (CI)
uv run pytest -n auto

# Полный CI pipeline
make ci
```

| Категория | Директория | Что тестирует | Нужна БД |
|-----------|-----------|---------------|----------|
| Unit | `tests/unit/` | Services, repositories, чистая логика | Нет |
| Integration | `tests/integration/` | Полный цикл запросов, API endpoints + БД | Да |
| Benchmark | `tests/benchmark/` | Пороги производительности | Да |

## Unit-тесты

Unit-тесты проверяют логику сервисов в изоляции. Они используют реальную `AsyncSession`, привязанную к тестовой транзакции, которая откатывается после каждого теста. Мокать session не нужно.

### Паттерн тестирования сервисов

```python
# tests/unit/modules/currency/test_services.py

async def _seed_character(session: AsyncSession) -> PlayerCharacter:
    user = User(id=uuid.uuid4(), wallet_addresses=[])
    session.add(user)
    await session.flush()

    character = PlayerCharacter(
        user_id=user.id,
        display_name=f"Hero_{uuid.uuid4().hex[:8]}",
        x=0,
        y=0,
    )
    session.add(character)
    await session.flush()
    return character


async def test_credit_creates_account(session: AsyncSession) -> None:
    """First credit to a character+currency creates a new account."""
    character = await _seed_character(session)

    await services.credit(session, _op(character.id, "GOLD", 100, "TEST"))
    balance = await services.get_balance(session, character.id, "GOLD")

    assert balance == 100
```

Fixture `session` определена в `tests/conftest.py`. Она привязана к тестовому connection и использует `join_transaction_mode="create_savepoint"`, что обеспечивает изоляцию данных каждого теста.

### Тестирование исключений

```python
# tests/unit/modules/characters/test_services.py

async def test_create_character_one_per_user(session: AsyncSession) -> None:
    """ConflictError when user already has a character."""
    await _seed_default_map(session)
    user_id = uuid.uuid4()
    await _seed_character(session, user_id=user_id)

    data = PlayerCharacterCreateDTO(display_name="AnotherHero")

    with pytest.raises(ConflictError, match="User already has a character"):
        await services.create_character(session, user_id, data)
```

Используйте `pytest.raises` с аргументом `match` для проверки и типа исключения, и текста ошибки.

### Seed-хелперы

Определяйте функции `_seed_*` в начале каждого тестового файла. Они создают доменные объекты через `session.add()` + `session.flush()`. Seed-хелперы позволяют тестам фокусироваться на тестируемом поведении.

```python
# tests/unit/modules/characters/test_services.py

async def _seed_user(session: AsyncSession, public_key: str | None = None) -> User:
    user = User(id=uuid.uuid4(), public_key=public_key, wallet_addresses=[])
    session.add(user)
    await session.flush()
    return user


async def _seed_default_map(session: AsyncSession) -> Map:
    default_map = Map(
        slug="starter-town",
        name="Starter Town",
        tiled_map_path="maps/starter.tmx",
        width=20, height=20,
        default_spawn_x=10, default_spawn_y=10,
        is_default=True,
    )
    session.add(default_map)
    await session.flush()
    return default_map
```

## Integration-тесты

Integration-тесты проверяют полный HTTP-цикл: запрос, router, service, repository, база данных. Они используют fixture `api_client`, которая подключается к FastAPI-приложению через ASGI transport.

### Паттерн тестирования endpoints

```python
# tests/integration/test_characters.py

async def test_create_character_endpoint(
    player_client: AsyncClient,
    default_map: dict[str, object],
) -> None:
    """POST /v1/characters/me creates character with default map spawn."""
    response = await player_client.post(
        "/v1/characters/me",
        json=build_character_payload(display_name="TestHero"),
    )
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["display_name"] == "TestHero"
    assert data["current_map_id"] == str(default_map["id"])
```

### Аутентификация в integration-тестах

Integration-тесты используют JWT cookies для аутентификации. Файл `tests/integration/conftest.py` предоставляет хелпер для создания пользователей с нужными permissions и генерации auth cookies.

```python
# tests/integration/test_characters.py

@pytest.fixture
async def player_client(
    api_client: AsyncClient,
    session: AsyncSession,
) -> AsyncClient:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_role",
        public_key="a" * 64,
    )
    api_client.cookies = _auth_cookies(user.id, perms)
    return api_client
```

### Paginated responses

```python
# tests/integration/test_characters.py

async def test_list_characters_admin_endpoint(
    admin_client: AsyncClient,
    session: AsyncSession,
) -> None:
    """GET /v1/characters returns paginated list for admin."""
    # ... seed data ...
    response = await admin_client.get("/v1/characters?limit=10&offset=0")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "items" in data
    assert "total" in data
    assert data["total"] >= 1
```

Все list-endpoints возвращают `PaginatedResponse` с полями `items`, `total`, `limit` и `offset`.

## Иерархия fixtures

Все fixtures определены в `tests/conftest.py`. Иерархия обеспечивает изоляцию тестов через откат транзакций.

| Fixture | Scope | Назначение |
|---------|-------|------------|
| `postgres_test_db_name` | session | Уникальное имя тестовой БД (xdist-safe) |
| `create_test_db_if_not_exists` | session | Создание/удаление тестовой БД |
| `connection` | session | Общий async connection |
| `migrate_database` | session | Однократный запуск Alembic migrations |
| `wrap_tests_with_transaction` | function | Begin/rollback транзакции для каждого теста |
| `session` | function | `AsyncSession`, привязанная к тестовой транзакции |
| `test_app` | function | FastAPI app с подмененным DI |
| `api_client` | function | `AsyncClient` для HTTP-запросов |

### Откат транзакций

Каждый тест выполняется внутри транзакции, которая автоматически откатывается.

```python
# tests/conftest.py

@pytest_asyncio.fixture(autouse=True)
async def wrap_tests_with_transaction(
    migrate_database: None, connection: AsyncConnection
) -> AsyncGenerator[None]:
    transaction = await connection.begin()
    yield
    await transaction.rollback()
```

Fixture `session` создает savepoints внутри этой транзакции:

```python
# tests/conftest.py

@pytest.fixture
async def session(connection: AsyncConnection) -> AsyncGenerator[AsyncSession]:
    async with AsyncSession(
        bind=connection, join_transaction_mode="create_savepoint"
    ) as session:
        yield session
```

Ручная очистка не нужна. После каждого теста база данных возвращается в чистое состояние после миграций.

### FakeSessionMaker

Fixture `test_app` подменяет session provider в DI-контейнере, чтобы приложение использовало тестовую транзакцию.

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

Для unit-тестов, которым нужна session вне DI-контейнера, `tests/mimic/session.py` предоставляет `FakeSessionMaker`:

```python
# tests/mimic/session.py

class FakeSessionMaker:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def __aenter__(self) -> AsyncSession:
        return self._session

    async def __aexit__(self, *args: object) -> None:
        pass
```

## Тестирование Event Bus

### Паттерн захвата событий

Создавайте новый `EventBus` для каждого теста. Подписывайте capture handler для сбора эмитированных событий.

```python
@pytest.fixture
def event_bus() -> EventBus:
    return EventBus()

@pytest.fixture
def captured_events(event_bus) -> list:
    events = []

    async def capture_all(event, session):
        events.append(event)

    event_bus.subscribe(CreatureCaptured, capture_all)
    event_bus.subscribe(BattleCompleted, capture_all)
    return events

async def test_battle_end_emits_event(
    session, event_bus, captured_events, battle
):
    service = BattleService(session, event_bus)
    await service.complete_battle(battle.id, winner_id)
    await session.flush()

    assert len(captured_events) == 1
    assert isinstance(captured_events[0], BattleCompleted)
    assert captured_events[0].winner_character_id == winner_id
```

### Изоляция handlers

Каждый тест получает свой экземпляр `EventBus`. Production handlers не влияют на тесты, если вы не зарегистрируете их явно.

```python
async def test_quest_progress_on_capture(session, species):
    event_bus = EventBus()
    event_bus.subscribe(CreatureCaptured, handle_quest_creature_captured)

    await event_bus.emit(
        CreatureCaptured(character_id=..., species_id=species.id, ...),
        session,
    )

    step = await quest_step_repo.get(player_quest_step_id)
    assert step.current_count == 1
```

## Соглашения

### Именование

Используйте паттерн `test_<действие>_<ожидаемый_результат>`:

```
test_credit_creates_account
test_debit_insufficient_funds
test_create_character_one_per_user
test_update_position_out_of_bounds
```

### Docstrings

Каждая тестовая функция имеет однострочный docstring, описывающий ожидаемое поведение:

```python
async def test_credit_creates_account(session: AsyncSession) -> None:
    """First credit to a character+currency creates a new account."""
```

### Типизация

Все тестовые функции имеют полную аннотацию возвращаемого типа (`-> None`). Для параметров используется `TYPE_CHECKING`:

```python
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession
```

### Организация тестового файла

Каждый тестовый файл использует комментарии-заголовки для группировки связанных тестов:

```python
# ── Test 1: Credit creates account ───────────────────────

async def test_credit_creates_account(session: AsyncSession) -> None:
    ...

# ── Test 2: Credit increases balance ─────────────────────

async def test_credit_increases_balance(session: AsyncSession) -> None:
    ...
```

### Правила

| Правило | Обоснование |
|---------|------------|
| Нет `sleep` в тестах | Используйте мокированное время или async events |
| Нет общего состояния между тестами | Тесты не должны зависеть от порядка выполнения |
| Fixtures строятся на fixtures | `funded_character` зависит от `character` зависит от `user` зависит от `session` |
| Модульный `conftest.py` для доменных fixtures | Каждая директория тестового модуля имеет свой conftest |
| Полная типизация | Совместимость со strict mypy во всей кодовой базе |

### Конфигурация

Конфигурация тестов находится в `pyproject.toml`:

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "session"
asyncio_default_test_loop_scope = "session"
addopts = "--cov-report json --cov-report xml --cov-report term-missing:skip-covered --cov-branch --cov=src --no-cov-on-fail"
```

Настройка `asyncio_mode = "auto"` означает, что `@pytest.mark.asyncio` на каждом тесте не нужен. Все async-функции запускаются автоматически через pytest-asyncio.

Порог coverage выставлен на 90% покрытия строк:

```toml
[tool.coverage-threshold]
line_coverage_min = 90
```

## Смотрите также

- [Database](../core-concepts/database.md) -- жизненный цикл session, flush vs commit, границы транзакций
- [Event System](../core-concepts/event-system.md) -- каталог событий, регистрация handlers, транзакционная целостность
- [Module Pattern](../core-concepts/module-pattern.md) -- models, dto, repositories, services, routers
- [Architecture: Testing](../../../architecture/testing.md) -- диаграмма иерархии fixtures, детали CI pipeline
