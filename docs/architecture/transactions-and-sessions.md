# Transactions & Session Management

## Core Principle

**Route handler = transaction boundary.** Each HTTP request gets one `AsyncSession`, performs all operations through services, and issues one `commit()` at the end. See [ADR-010](adr/010-one-session-per-request.md).

## Session Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Created: async with db_session_maker as session
    Created --> Active: First query / flush

    state Active {
        [*] --> ServiceA: Service(session).do_work()
        ServiceA --> Flushed: flush()
        Flushed --> ServiceB: Service(session).do_work()
        ServiceB --> Flushed2: flush()
        Flushed2 --> EventBus: event_bus.emit(event, session)
        EventBus --> HandlerFlush: handler flush()
    }

    Active --> Committed: session.commit()
    Active --> RolledBack: exception raised
    Committed --> [*]
    RolledBack --> [*]
```

```mermaid
sequenceDiagram
    participant R as Route Handler
    participant SA as Service A
    participant SB as Service B
    participant EB as EventBus
    participant H as Event Handler
    participant DB as PostgreSQL

    R->>R: async with db_session_maker as session

    R->>SA: ServiceA(session).do_work()
    SA->>DB: INSERT/UPDATE (flush)
    DB-->>SA: OK

    R->>SB: ServiceB(session).do_work()
    SB->>DB: INSERT/UPDATE (flush)
    DB-->>SB: OK

    R->>EB: event_bus.emit(event, session)
    EB->>H: handler(event, session)
    H->>DB: INSERT (flush)
    DB-->>H: OK

    R->>DB: session.commit()
    DB-->>R: Transaction committed

    Note over R,DB: Exception at any point → automatic rollback
```

## Services Never Commit

Services receive an `AsyncSession` in their constructor. They use `flush()` to send SQL but **never call `commit()`**.

```python
class CurrencyService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._repo = CurrencyAccountRepository(session)

    async def credit(self, character_id: UUID, currency: str, amount: int, reason: str) -> None:
        account = await self._repo.get_or_create(character_id, currency)
        account.balance += amount
        self._session.add(account)
        await self._session.flush()  # flush, NOT commit

        tx = CurrencyTransaction(account_id=account.id, amount=amount, reason=reason)
        self._session.add(tx)
        await self._session.flush()
```

### flush() vs commit()

| Operation | Effect | Transaction State |
|-----------|--------|-------------------|
| `flush()` | Sends SQL to DB, assigns PKs | Still in transaction, can be rolled back |
| `commit()` | Finalizes transaction, makes changes permanent | Transaction closed |

`flush()` allows the route handler to coordinate multiple services atomically. If any service raises, `AsyncSession.__aexit__` rolls back everything.

## Cross-Module Atomicity

When a route handler needs operations across multiple modules, all services share the same session:

```python
async with db_session_maker as session:
    char_service = PlayerCharacterService(session)
    currency_service = CurrencyService(session)

    character = await char_service.create(user_id, create_dto)
    await currency_service.credit(character.id, "GOLD", 500, "CHARACTER_CREATION")
    await currency_service.credit(character.id, "TOKECOIN", 500, "CHARACTER_CREATION")

    await session.commit()  # All or nothing
```

If `currency_service.credit()` fails, the character creation is also rolled back.

## Savepoints

Savepoints (`session.begin_nested()`) are used only for batch operations where partial success is acceptable.

### Decision Table

| Scenario | Use Savepoint? | Reason |
|----------|---------------|--------|
| Single request, single operation | No | Outer transaction sufficient |
| Quest completion + rewards | No | Must be all-or-nothing |
| Trade settlement | No | Must be atomic (both sides or neither) |
| Auction batch settlement | **Yes** | Individual failures shouldn't block others |
| Bulk NPC import | **Yes** | Skip invalid entries, process valid ones |

### Example: Auction Settlement

```python
async def settle_expired_auctions(self, batch_size: int = 100) -> int:
    listings = await self._repo.get_expired_active(limit=batch_size)
    settled_count = 0

    for listing in listings:
        async with self._session.begin_nested():
            try:
                await self._settle_single(listing)
                settled_count += 1
            except Exception:
                logger.exception(f"Failed to settle auction {listing.id}")
                continue

    return settled_count
```

Each auction settles in its own savepoint. One failure doesn't affect others.

## WebSocket Transaction Pattern

WebSocket connections are long-lived. Each message that touches the database gets its own session:

```python
async def handle_battle_action(character_id: UUID, message: WSMessage) -> None:
    async with db_session_maker() as session:
        # submit_action resolves move from DB (validates creature knows move, checks PP > 0,
        # decrements PP via flush). Returns None if waiting for opponent.
        result = await battle_service.submit_action(session, session_manager, character_id, action_dto)

        if result is not None:
            await session.commit()  # PP decrement + turn persistence committed together
        # If result is None, session closes without commit → PP flush rolled back

    # Send results via WebSocket (outside transaction)
    await connection_manager.send_to(character_id, result.to_dict())
```

### Why Session Per Message (Not Per Connection)

1. **Long-lived connections**: WebSocket connections last minutes/hours; holding a session that long wastes DB pool connections
2. **Isolation**: each message is an independent operation
3. **Error recovery**: a failed message doesn't poison the session for subsequent messages
4. **Pool utilization**: sessions are returned to the pool between messages

## AsyncSessionMaker

Current implementation (`src/db/session.py`):

```python
class AsyncSessionMaker:
    _engine = create_async_engine(
        url=settings.db.get_url().get_secret_value(),
        pool_size=8, max_overflow=4,
        pool_timeout=10, pool_recycle=300,
        pool_pre_ping=True,
    )
    _sessionmaker = async_sessionmaker(
        bind=_engine, autoflush=False, autocommit=False,
    )
```

Key settings:
- `autoflush=False` — explicit `flush()` required (no implicit SQL on query)
- `autocommit=False` — explicit `commit()` required
- See [ADR-017](adr/017-lazy-engine-initialization.md) for planned lazy initialization

## Anti-Patterns

### Don't: commit inside services

```python
# BAD
class MyService:
    async def create(self, data):
        ...
        await self._session.commit()  # Breaks transaction boundary
```

### Don't: multiple commits per request

```python
# BAD
async with db_session_maker as session:
    await service_a.do_work(session)
    await session.commit()  # First commit
    await service_b.do_work(session)
    await session.commit()  # Not atomic with first!
```

### Don't: share session across requests

```python
# BAD — session is request-scoped, not application-scoped
app_session = AsyncSessionMaker()  # Module-level session
```

### Don't: unnecessary savepoints

```python
# BAD — just let the outer transaction handle it
async with session.begin_nested():
    await service.create(data)  # Unnecessary savepoint
```

### Don't: hold session during external I/O

```python
# BAD — holds DB connection while waiting for external API
async with db_session_maker as session:
    data = await external_api.fetch()  # Holds session idle
    await service.process(session, data)
    await session.commit()

# BETTER
data = await external_api.fetch()  # Fetch outside session
async with db_session_maker as session:
    await service.process(session, data)
    await session.commit()
```
