# Testing Strategy

pytest + pytest-asyncio for async tests, httpx for ASGI client, transaction rollback for isolation.

## Test Structure

```
tests/
├── conftest.py                    # Common fixtures (session, api_client, test_app)
├── mimic/
│   └── session.py                 # FakeSessionMaker for unit tests
├── benchmark/                     # Performance tests
├── integration/                   # API endpoint + DB tests
│   ├── conftest.py                # Integration-specific fixtures
│   ├── test_auth.py
│   ├── test_characters.py
│   ├── test_creatures.py
│   ├── test_battles.py
│   ├── test_quests.py
│   ├── test_economy.py
│   └── test_tournaments.py
└── unit/                          # Isolated unit tests
    └── modules/
        ├── auth/
        │   ├── conftest.py        # Auth-specific fixtures
        │   ├── test_services.py
        │   ├── test_repositories.py
        │   └── test_routers.py
        ├── characters/
        ├── creatures/
        ├── currency/
        ├── battles/
        ├── evolution/
        ├── breeding/
        ├── quests/
        ├── economy/
        └── tournaments/
```

## Test Categories

| Category | Directory | Markers | What it tests | DB required |
|----------|-----------|---------|---------------|-------------|
| Unit | `tests/unit/` | `@pytest.mark.unit` | Services, repositories, pure logic | No (mocked) |
| Integration | `tests/integration/` | `@pytest.mark.integration` | Full request cycle, API → DB | Yes |
| Benchmark | `tests/benchmark/` | `@pytest.mark.benchmark` | Performance thresholds | Yes |

### Commands

```bash
uv run pytest -k unit -v              # Unit tests only
uv run pytest -k integration -v       # Integration tests only
uv run pytest -k "not benchmark" -v   # Exclude benchmarks

# Module-specific
uv run pytest tests/unit/modules/battles/ -v
uv run pytest tests/unit/modules/currency/test_services.py -v

# Specific test
uv run pytest -k "test_credit_creates_transaction" -v
```

## Fixture Hierarchy

```mermaid
graph TD
    E[db_engine] --> C[connection]
    C --> MIG[migrate_database]
    MIG --> TX[wrap_tests_with_transaction]
    C --> S[session]
    S --> U[user]
    U --> CH[character]
    CH --> FC[funded_character]
    CH --> CR[creature]
    CR --> PC[party_creature]
    CH --> SC[second_creature]
    CH --> INV[inventory_items]
    S --> U2[second_user]
    U2 --> CH2[second_character]

    S --> TA[test_app]
    TA --> AC[api_client]

    style TX fill:#f9f,stroke:#333
    style S fill:#bbf,stroke:#333
```

### Base Fixtures (`tests/conftest.py`)

```python
@pytest.fixture(scope="session")
def postgres_test_db_name(request):
    """Generate test DB name with xdist worker suffix."""
    db_name = f"test-{settings.db.name}"
    xdist_suffix = getattr(request.config, "workerinput", {}).get("workerid")
    if xdist_suffix:
        db_name += f"_{xdist_suffix}"
    return db_name

@pytest_asyncio.fixture(autouse=True)
async def wrap_tests_with_transaction(migrate_database, connection):
    """Wrap each test in a transaction that rolls back after."""
    await connection.begin()
    yield
    await connection.rollback()

@pytest.fixture
async def session(connection) -> AsyncGenerator[AsyncSession]:
    """Provide an AsyncSession bound to the test transaction."""
    async with AsyncSession(bind=connection) as session:
        yield session

@pytest.fixture
def test_app(session) -> FastAPIWrapper:
    """Create app with overridden db_session_maker for test isolation."""
    app = get_app()
    app.container.db_session_maker.override(FakeSessionMaker(session))
    return app

@pytest.fixture
async def api_client(test_app) -> AsyncGenerator[AsyncClient]:
    """ASGI test client for endpoint testing."""
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://0.0.0.0/") as client:
        yield client
    test_app.container.db_session_maker.reset_override()
```

### Module-Specific Fixtures

```python
# tests/unit/modules/creatures/conftest.py
@pytest.fixture
async def species(session) -> CreatureSpecies:
    """Create a test creature species with known base stats."""
    species = CreatureSpecies(
        slug="test-creature", name="Test Creature", tokedex_number=1,
        base_hp=45, base_attack=49, base_defense=49,
        base_special_attack=65, base_special_defense=65, base_speed=45,
        primary_type="grass", catch_rate=45,
    )
    session.add(species)
    await session.flush()
    return species

@pytest.fixture
async def creature(session, character, species) -> PlayerCreature:
    """Create a test creature instance."""
    creature = PlayerCreature(
        owner_character_id=character.id, species_id=species.id,
        level=5, nature="adamant",
        iv_hp=15, iv_attack=20, iv_defense=10,
        iv_special_attack=12, iv_special_defense=18, iv_speed=25,
    )
    session.add(creature)
    await session.flush()
    return creature
```

### Composed Fixtures

```python
@pytest.fixture
async def funded_character(session, character) -> PlayerCharacter:
    """Character with GOLD and TOKECOIN balances."""
    currency_service = CurrencyService(session)
    await currency_service.credit(character.id, "GOLD", 5000, "TEST_SETUP")
    await currency_service.credit(character.id, "TOKECOIN", 5000, "TEST_SETUP")
    return character

@pytest.fixture
async def battle_ready_characters(session, character, second_character, species):
    """Two characters each with a creature in party, ready to battle."""
    ...
```

## Transaction Rollback Strategy

Every test runs inside a transaction that automatically rolls back:

```mermaid
sequenceDiagram
    participant T as Test
    participant TX as Transaction
    participant DB as PostgreSQL

    TX->>DB: BEGIN
    T->>DB: INSERT user
    T->>DB: INSERT character
    T->>DB: Test assertions
    TX->>DB: ROLLBACK
    Note over DB: All test data removed
```

- Session-scoped `connection` is shared across all tests
- Each test starts a new transaction via `wrap_tests_with_transaction`
- After the test, the transaction is rolled back
- The database returns to its migration-clean state

## Mock Strategy

### Unit Tests: AsyncMock

Unit tests mock all dependencies. Services get mocked repositories and sessions.

```python
async def test_credit_creates_transaction():
    session = AsyncMock(spec=AsyncSession)
    repo = AsyncMock(spec=CurrencyAccountRepository)
    repo.get_or_create.return_value = CurrencyAccount(
        id=uuid4(), owner_character_id=uuid4(),
        currency_code="GOLD", balance=100,
    )

    service = CurrencyService(session)
    service._repo = repo

    await service.credit(character_id, "GOLD", 50, "TEST")

    repo.get_or_create.assert_called_once()
    assert session.add.call_count == 2  # account + transaction
    session.flush.assert_called()
```

### Integration Tests: Real Services + Real DB

Integration tests use real services with a real database. Transaction rollback handles cleanup.

```python
async def test_shop_buy_deducts_gold(api_client, funded_character, shop_with_items, auth_headers):
    response = await api_client.post(
        f"/v1/economy/shops/{shop_slug}/buy",
        json={"item_template_id": str(item_id), "quantity": 1},
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["new_balance"] < 5000
```

### FakeSessionMaker (`tests/mimic/session.py`)

For router-level unit tests, `FakeSessionMaker` provides a controllable session without a real database:

```python
class FakeSessionMaker:
    """Test double for AsyncSessionMaker that wraps a mock/real session."""

    def __init__(self, session: AsyncSession | AsyncMock) -> None:
        self._session = session

    async def __aenter__(self) -> AsyncSession:
        return self._session

    async def __aexit__(self, *args) -> None:
        pass
```

Used in `test_app` fixture to override the DI container's `db_session_maker`.

## Event Bus Testing

### Captured Events Pattern

```python
@pytest.fixture
def event_bus() -> EventBus:
    return EventBus()

@pytest.fixture
def captured_events(event_bus) -> list:
    """Capture all emitted events for assertion."""
    events = []

    async def capture_all(event, session):
        events.append(event)

    event_bus.subscribe(CreatureCaptured, capture_all)
    event_bus.subscribe(BattleCompleted, capture_all)
    event_bus.subscribe(ItemAcquired, capture_all)

    return events

async def test_battle_end_emits_event(session, event_bus, captured_events, battle):
    service = BattleService(session, event_bus)
    await service.complete_battle(battle.id, winner_id)
    await session.flush()

    assert len(captured_events) == 1
    assert isinstance(captured_events[0], BattleCompleted)
    assert captured_events[0].winner_character_id == winner_id
```

### Handler Isolation

Each test gets its own `EventBus` instance. Production handlers don't affect tests unless explicitly registered:

```python
async def test_quest_progress_on_capture(session, species):
    event_bus = EventBus()
    event_bus.subscribe(CreatureCaptured, handle_quest_creature_captured)

    # Set up quest with "capture species X" step
    ...

    await event_bus.emit(CreatureCaptured(character_id=..., species_id=species.id, ...), session)

    step = await quest_step_repo.get(player_quest_step_id)
    assert step.current_count == 1
```

## Test Conventions

1. **Transaction rollback**: every test runs in a transaction that rolls back automatically
2. **Fixtures build on fixtures**: `funded_character` → `character` → `user` → `session`
3. **No shared state**: tests must not depend on execution order
4. **Module conftest.py**: each test module directory has its own conftest with domain fixtures
5. **Naming**: `test_<action>_<expected_result>` (e.g., `test_credit_increases_balance`)
6. **Markers**: `@pytest.mark.unit`, `@pytest.mark.integration`, `@pytest.mark.benchmark`
7. **No sleep in tests**: use mocked time or async events for timing-dependent logic

## CI Pipeline

```bash
make ci  # Full CI pipeline
```

Includes:
1. `make fmt` — code formatting (ruff format)
2. `make lint` — linting (ruff check + mypy strict)
3. `make db` — create test database + run migrations
4. `make test` — run all tests with coverage

### Coverage Thresholds

Coverage is enforced via `coverage-threshold` in CI. New code must maintain or improve coverage. Coverage reports are generated with `pytest --cov`.
