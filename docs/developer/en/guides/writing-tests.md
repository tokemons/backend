# Writing Tests

Every module in Tokemons API ships with unit and integration tests. This guide covers the test structure, fixtures, conventions, and patterns you need to write reliable tests.

## Test Structure

```
tests/
├── conftest.py                    # Common fixtures (session, api_client, test_app)
├── mimic/
│   └── session.py                 # FakeSessionMaker for unit tests
├── unit/                          # Isolated logic tests (no real DB)
│   └── modules/
│       ├── auth/
│       │   ├── conftest.py        # Auth-specific fixtures
│       │   ├── test_services.py
│       │   ├── test_repositories.py
│       │   └── ...
│       ├── characters/
│       ├── currency/
│       ├── battles/
│       └── ...
├── integration/                   # Full request cycle tests (real DB)
│   ├── conftest.py                # Integration-specific fixtures
│   ├── test_characters.py
│   ├── test_currency.py
│   ├── test_battles.py
│   └── ...
└── benchmark/                     # Performance threshold tests
```

## Running Tests

```bash
# All tests
uv run pytest

# By category
uv run pytest -k unit -v
uv run pytest -k integration -v
uv run pytest -k "not benchmark" -v

# By module
uv run pytest tests/unit/modules/battles/ -v
uv run pytest tests/unit/modules/currency/test_services.py -v

# Single test by name
uv run pytest -k "test_credit_creates_account" -v

# Parallel execution (CI)
uv run pytest -n auto

# Full CI pipeline
make ci
```

| Category | Directory | What it tests | DB required |
|----------|-----------|---------------|-------------|
| Unit | `tests/unit/` | Services, repositories, pure logic | No |
| Integration | `tests/integration/` | Full request cycle, API endpoints + DB | Yes |
| Benchmark | `tests/benchmark/` | Performance thresholds | Yes |

## Unit Tests

Unit tests validate service logic in isolation. They use a real `AsyncSession` bound to a test transaction that rolls back after each test. No mocking of the session is needed.

### Service test pattern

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

The `session` fixture comes from `tests/conftest.py`. It is bound to the test connection and uses `join_transaction_mode="create_savepoint"` so each test's data is isolated.

### Testing exceptions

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

Use `pytest.raises` with the `match` argument to verify both the exception type and the error message.

### Seed helpers

Define `_seed_*` helper functions at the top of each test file. They create domain objects via `session.add()` + `session.flush()`. Seed helpers keep tests focused on the behavior being tested.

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

## Integration Tests

Integration tests exercise the full HTTP cycle: request, router, service, repository, database. They use the `api_client` fixture which connects to the FastAPI app via ASGI transport.

### Endpoint test pattern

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

### Authentication in integration tests

Integration tests use JWT cookies for authentication. The `tests/integration/conftest.py` file provides a helper to create users with specific permissions and generate auth cookies.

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

List endpoints always return `PaginatedResponse` with `items`, `total`, `limit`, and `offset`.

## Fixture Hierarchy

All fixtures are defined in `tests/conftest.py`. The hierarchy ensures test isolation through transaction rollback.

| Fixture | Scope | Purpose |
|---------|-------|---------|
| `postgres_test_db_name` | session | Generate unique test DB name (xdist-safe) |
| `create_test_db_if_not_exists` | session | Create/teardown test database |
| `connection` | session | Shared async connection |
| `migrate_database` | session | Run Alembic migrations once |
| `wrap_tests_with_transaction` | function | Begin/rollback transaction per test |
| `session` | function | `AsyncSession` bound to test transaction |
| `test_app` | function | FastAPI app with overridden DI |
| `api_client` | function | `AsyncClient` for HTTP requests |

### Transaction rollback

Every test runs inside a transaction that automatically rolls back.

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

The `session` fixture creates savepoints within this transaction:

```python
# tests/conftest.py

@pytest.fixture
async def session(connection: AsyncConnection) -> AsyncGenerator[AsyncSession]:
    async with AsyncSession(
        bind=connection, join_transaction_mode="create_savepoint"
    ) as session:
        yield session
```

No manual cleanup is needed. The database returns to its migration-clean state after every test.

### FakeSessionMaker

The `test_app` fixture overrides the DI container's session provider so the app uses the test transaction session.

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

For unit tests that need a session outside the DI container, `tests/mimic/session.py` provides `FakeSessionMaker`:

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

## Event Bus Testing

### Captured events pattern

Create a fresh `EventBus` per test. Subscribe a capture handler to collect emitted events.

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

### Handler isolation

Each test gets its own `EventBus` instance. Production handlers do not affect tests unless you register them explicitly.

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

## Conventions

### Naming

Use the pattern `test_<action>_<expected_result>`:

```
test_credit_creates_account
test_debit_insufficient_funds
test_create_character_one_per_user
test_update_position_out_of_bounds
```

### Docstrings

Every test function has a one-line docstring describing the expected behavior:

```python
async def test_credit_creates_account(session: AsyncSession) -> None:
    """First credit to a character+currency creates a new account."""
```

### Type annotations

All test functions have full return type annotations (`-> None`). Parameters use `TYPE_CHECKING` imports:

```python
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession
```

### Test file organization

Each test file uses comment headers to group related tests:

```python
# ── Test 1: Credit creates account ───────────────────────

async def test_credit_creates_account(session: AsyncSession) -> None:
    ...

# ── Test 2: Credit increases balance ─────────────────────

async def test_credit_increases_balance(session: AsyncSession) -> None:
    ...
```

### Rules

| Rule | Rationale |
|------|-----------|
| No `sleep` in tests | Use mocked time or async events |
| No shared state between tests | Tests must not depend on execution order |
| Fixtures build on fixtures | `funded_character` depends on `character` depends on `user` depends on `session` |
| Module `conftest.py` for domain fixtures | Each test module directory has its own conftest |
| Full type annotations | Consistent with strict mypy across the codebase |

### Configuration

Test configuration lives in `pyproject.toml`:

```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "session"
asyncio_default_test_loop_scope = "session"
addopts = "--cov-report json --cov-report xml --cov-report term-missing:skip-covered --cov-branch --cov=src --no-cov-on-fail"
```

The `asyncio_mode = "auto"` setting means you do not need `@pytest.mark.asyncio` on every test. All async test functions run automatically with pytest-asyncio.

Coverage threshold is enforced at 90% line coverage:

```toml
[tool.coverage-threshold]
line_coverage_min = 90
```

## See also

- [Database](../core-concepts/database.md) -- session lifecycle, flush vs commit, transaction boundaries
- [Event System](../core-concepts/event-system.md) -- event catalog, handler registration, transactional integrity
- [Module Pattern](../core-concepts/module-pattern.md) -- models, dto, repositories, services, routers
- [Architecture: Testing](../../../architecture/testing.md) -- fixture hierarchy diagram, CI pipeline details
