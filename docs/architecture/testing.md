# Testing Architecture

## Test Structure

```
tests/
├── conftest.py                    # Common fixtures (session, api_client, etc.)
├── mimic/                         # Test doubles (stubs, fakes)
│   └── session.py                 # FakeSessionMaker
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
        │   ├── test_services.py
        │   └── test_repositories.py
        ├── creatures/
        │   ├── test_services.py
        │   ├── test_stat_calculator.py
        │   └── test_party_service.py
        ├── currency/
        │   └── test_services.py
        ├── battles/
        │   ├── test_damage_calculator.py
        │   ├── test_turn_resolver.py
        │   └── test_stat_stages.py
        ├── evolution/
        │   └── test_services.py
        ├── breeding/
        │   ├── test_compatibility.py
        │   └── test_services.py
        ├── quests/
        │   ├── test_services.py
        │   └── test_trigger_service.py
        ├── economy/
        │   ├── test_shop_service.py
        │   ├── test_auction_service.py
        │   └── test_trading_service.py
        └── tournaments/
            ├── test_bracket_service.py
            └── test_match_service.py
```

## Fixture Hierarchy

Fixtures build on each other, following the data dependency chain:

```
session (AsyncSession with transaction rollback)
  └── user (User with "player" role)
        └── character (PlayerCharacter on default map)
              ├── funded_character (character + GOLD + TOKECOIN accounts)
              ├── creature (PlayerCreature with random IVs, level 5)
              │     └── party_creature (creature added to party slot 0)
              ├── second_creature (another creature for party/battle tests)
              └── inventory_items (items in player inventory)
```

### Base Fixtures (tests/conftest.py)

```python
@pytest.fixture
async def session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    """Provide a transactional session that rolls back after test."""
    async with db_engine.connect() as conn:
        async with conn.begin() as transaction:
            session = AsyncSession(bind=conn, join_transaction_block=True)
            yield session
            await transaction.rollback()

@pytest.fixture
async def api_client(app) -> AsyncGenerator[AsyncClient, None]:
    """ASGI test client for endpoint testing."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client

@pytest.fixture
async def user(session: AsyncSession) -> User:
    """Create a test user with 'player' role."""
    user = User(public_key="a" * 64, username="test_user")
    session.add(user)
    await session.flush()
    # Assign player role
    ...
    return user

@pytest.fixture
async def second_user(session: AsyncSession) -> User:
    """Create a second test user for multi-user scenarios."""
    ...
```

### Module-Specific Fixtures

```python
# tests/unit/modules/creatures/conftest.py

@pytest.fixture
async def species(session: AsyncSession) -> CreatureSpecies:
    """Create a test creature species with known base stats."""
    species = CreatureSpecies(
        slug="test-creature",
        name="Test Creature",
        pokedex_number=1,
        base_hp=45, base_attack=49, base_defense=49,
        base_special_attack=65, base_special_defense=65, base_speed=45,
        base_experience_yield=64,
        primary_type="grass",
        catch_rate=45,
    )
    session.add(species)
    await session.flush()
    return species

@pytest.fixture
async def creature(session: AsyncSession, character, species) -> PlayerCreature:
    """Create a test creature instance."""
    creature = PlayerCreature(
        owner_character_id=character.id,
        species_id=species.id,
        level=5,
        nature="adamant",
        iv_hp=15, iv_attack=20, iv_defense=10,
        iv_special_attack=12, iv_special_defense=18, iv_speed=25,
        # ... computed stats
    )
    session.add(creature)
    await session.flush()
    return creature
```

### Composed Fixtures for Complex Scenarios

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
    """Two characters each with a creature in their party, ready to battle."""
    ...
```

## Mock Strategy

### Unit Tests: AsyncMock

Unit tests mock all dependencies. Services get mocked repositories and sessions.

```python
# tests/unit/modules/currency/test_services.py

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

Integration tests use real services with a real database (transactional rollback).

```python
# tests/integration/test_economy.py

async def test_shop_buy_deducts_gold(api_client, funded_character, shop_with_items, auth_headers):
    response = await api_client.post(
        f"/v1/economy/shops/{shop_slug}/buy",
        json={"item_template_id": str(item_id), "quantity": 1},
        headers=auth_headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["new_balance"] < 5000
```

### FakeSessionMaker (tests/mimic/session.py)

For router-level unit tests, FakeSessionMaker provides a controllable session without DB:

```python
class FakeSessionMaker:
    """Test double for AsyncSessionMaker that wraps a mock session."""

    def __init__(self, session: AsyncSession | AsyncMock) -> None:
        self._session = session

    async def __aenter__(self) -> AsyncSession:
        return self._session

    async def __aexit__(self, *args) -> None:
        pass
```

## Event Bus Testing

### Subscribe Test Handlers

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

    # Subscribe to all event types of interest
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

### Test Handler Isolation

Each test gets its own EventBus instance. Handlers registered in production code don't affect tests unless explicitly set up:

```python
async def test_quest_progress_on_capture(session, species):
    """Test that capturing a creature advances quest progress."""
    event_bus = EventBus()

    # Register only the handler under test
    event_bus.subscribe(CreatureCaptured, handle_quest_creature_captured)

    # Set up quest with "capture species X" step
    ...

    # Emit event
    await event_bus.emit(CreatureCaptured(character_id=..., species_id=species.id, ...), session)

    # Verify quest step progress
    step = await quest_step_repo.get(player_quest_step_id)
    assert step.current_count == 1
```

## Cross-Module Integration Tests

For workflows that span multiple modules, integration tests exercise the full stack:

```python
# tests/integration/test_quest_workflow.py

async def test_full_quest_lifecycle(session, funded_character, npc, species):
    """Test: accept quest -> capture creature -> quest auto-completes -> rewards granted."""
    # 1. Create quest template with "capture species" step
    quest_service = QuestService(session)
    quest = await create_quest_with_capture_step(session, npc.id, species.id)

    # 2. Accept quest
    player_quest = await quest_service.accept(funded_character.id, quest.id)

    # 3. Simulate creature capture (emit event)
    event_bus = EventBus()
    register_quest_handlers(event_bus)
    await event_bus.emit(
        CreatureCaptured(character_id=funded_character.id, species_id=species.id, ...),
        session,
    )

    # 4. Check quest auto-completed (no turn-in NPC)
    updated_quest = await quest_service.get_progress(funded_character.id, quest.id)
    assert updated_quest.status == "completed"

    # 5. Check rewards granted
    currency_service = CurrencyService(session)
    balance = await currency_service.get_balance(funded_character.id, "GOLD")
    assert balance > 0  # reward was granted
```

## Test Categories

```bash
# Run by category
uv run pytest -k unit -v              # Unit tests only
uv run pytest -k integration -v       # Integration tests only
uv run pytest -k "not benchmark" -v   # Exclude benchmarks

# Run module-specific
uv run pytest tests/unit/modules/battles/ -v
uv run pytest tests/unit/modules/currency/test_services.py -v

# Run specific test
uv run pytest -k "test_credit_creates_transaction" -v
```

## Test Conventions

1. **Transaction rollback**: every test runs in a transaction that rolls back automatically
2. **Fixtures build on fixtures**: `funded_character` depends on `character`, which depends on `user`
3. **No shared state**: tests must not depend on execution order
4. **Module conftest.py**: each test module directory has its own conftest with domain fixtures
5. **Naming**: `test_<action>_<expected_result>` (e.g., `test_credit_increases_balance`)
6. **Markers**: `@pytest.mark.unit`, `@pytest.mark.integration`, `@pytest.mark.benchmark`
