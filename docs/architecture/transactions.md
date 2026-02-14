# Transaction Management

## Core Principle

**Route handler = transaction boundary.** Each HTTP request gets one `AsyncSession`, performs all operations, and issues one `commit()` at the end.

```python
@router.post("/{quest_id}/complete")
@inject
async def complete_quest(
    quest_id: UUID,
    user: CurrentUser,
    db_session_maker: Annotated[AsyncSessionMaker, Depends(Provide[Container.db_session_maker])],
) -> QuestCompletedDTO:
    async with db_session_maker as session:
        # All services share the same session
        quest_service = QuestService(session)
        currency_service = CurrencyService(session)
        inventory_service = PlayerInventoryService(session)

        quest = await quest_service.complete(character_id, quest_id)
        rewards = await grant_rewards(quest, currency_service, inventory_service)

        await session.commit()  # Single commit for everything
        return QuestCompletedDTO(quest=quest, rewards=rewards)
```

## Services Don't Commit

Services receive an `AsyncSession` in their constructor and use it for all operations. They **never** call `session.commit()`.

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

        # Log transaction
        tx = CurrencyTransaction(account_id=account.id, amount=amount, reason=reason)
        self._session.add(tx)
        await self._session.flush()
```

### Why flush() not commit()

- `flush()` sends SQL to the database but does not finalize the transaction
- This allows the route handler to coordinate multiple services atomically
- If any service raises, the `async with` block exits with an exception, and `AsyncSession.__aexit__` rolls back everything

## Cross-Module Atomicity

When a route handler needs operations across multiple modules, all services share the same session:

```python
# Character creation: creates character + currency accounts + party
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

### Use Case: Auction Settlement

```python
async def settle_expired_auctions(self, batch_size: int = 100) -> int:
    """Settle a batch of expired auctions.

    Each auction is settled in its own savepoint.
    If one settlement fails, it doesn't affect others.
    """
    listings = await self._repo.get_expired_active(limit=batch_size)
    settled_count = 0

    for listing in listings:
        async with self._session.begin_nested():
            try:
                await self._settle_single(listing)
                settled_count += 1
            except Exception:
                # Savepoint rolls back just this listing
                logger.exception(f"Failed to settle auction {listing.id}")
                continue

    return settled_count
```

### When to Use Savepoints

| Scenario | Use Savepoint? | Reason |
|----------|---------------|--------|
| Single request, single operation | No | Outer transaction sufficient |
| Quest completion + rewards | No | Must be all-or-nothing |
| Auction batch settlement | Yes | Individual failures shouldn't block others |
| Bulk NPC import | Yes | Skip invalid entries, process valid ones |
| Trade settlement | No | Must be atomic (both sides or neither) |

## WebSocket Transaction Pattern

Each WebSocket message that touches the database gets its own session:

```python
async def handle_message(character_id: UUID, message: WSMessage) -> None:
    # New session per message
    async with AsyncSessionMaker() as session:
        service = BattleService(session)
        result = await service.process_action(character_id, message.payload)
        await session.commit()

    # Send result via WebSocket (outside transaction)
    await connection_manager.send_to(character_id, result.to_dict())
```

### Why Not Keep Session Open for WS Lifetime

1. **Long-lived connections**: WebSocket connections last minutes/hours; holding a session that long wastes DB pool connections
2. **Isolation**: each message is an independent operation
3. **Error recovery**: a failed message doesn't poison the session for subsequent messages

## AsyncSession Lifecycle

```
Request arrives
  └── Route handler: async with db_session_maker as session
        ├── Service A(session).do_work()  →  flush()
        ├── Service B(session).do_work()  →  flush()
        ├── EventBus.emit(event, session)
        │     ├── Handler 1(session)      →  flush()
        │     └── Handler 2(session)      →  flush()
        └── session.commit()              →  finalize everything
              (or rollback on exception)
```

## AsyncSessionMaker Implementation

```python
class AsyncSessionMaker:
    """Context manager that creates and manages an AsyncSession."""

    async def __aenter__(self) -> AsyncSession:
        # Creates a new session from the session factory
        return await self._session.__aenter__()

    async def __aexit__(self, exc_type, exc_value, traceback) -> None:
        # If exception: rolls back
        # If no exception: does NOT auto-commit (autocommit=False)
        return await self._session.__aexit__(exc_type, exc_value, traceback)
```

Key settings:
- `autoflush=False` — explicit flush() required
- `autocommit=False` — explicit commit() required
- Pool: `pool_size=8`, `max_overflow=4`, `pool_timeout=10`, `pool_recycle=300`

## Transaction Anti-Patterns

### Don't: Commit inside services

```python
# BAD
class MyService:
    async def create(self, data):
        ...
        await self._session.commit()  # Don't do this
```

### Don't: Multiple commits per request

```python
# BAD
async with db_session_maker as session:
    await service_a.do_work(session)
    await session.commit()  # First commit
    await service_b.do_work(session)
    await session.commit()  # Second commit — not atomic!
```

### Don't: Share session across requests

```python
# BAD — session is request-scoped, not application-scoped
app_session = AsyncSessionMaker()  # Don't store at module level
```

### Don't: Use savepoints for single-request atomicity

```python
# BAD — just let the outer transaction handle it
async with session.begin_nested():
    await service.create(data)  # Unnecessary savepoint
```
