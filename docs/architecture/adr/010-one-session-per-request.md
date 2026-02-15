# ADR-010: One AsyncSession per Request

**Status**: Accepted
**Date**: 2026-02-14

## Context

A single HTTP request often requires operations across multiple services (e.g., quest completion triggers currency rewards, inventory grants, and event emission). These operations must either all succeed or all fail.

Two approaches exist for managing database sessions across services within a single request:

1. **Shared session**: one `AsyncSession` created in the route handler, passed to all services
2. **Independent sessions**: each service creates its own session from a pool

## Decision

One `AsyncSession` per request, created in the route handler and shared by all services. The route handler is the sole owner of the transaction boundary.

```python
@router.post("/{quest_id}/complete")
async def complete_quest(quest_id: UUID, ...) -> QuestCompletedDTO:
    async with db_session_maker as session:
        quest_service = QuestService(session)
        currency_service = CurrencyService(session)
        inventory_service = PlayerInventoryService(session)

        quest = await quest_service.complete(character_id, quest_id)
        rewards = await grant_rewards(quest, currency_service, inventory_service)

        await session.commit()  # Single commit for everything
```

**Rules**:

1. Route handler creates the session via `async with db_session_maker as session`
2. All services receive the same `session` in their constructor
3. Services call `flush()` (not `commit()`) to send SQL without finalizing
4. Route handler calls `session.commit()` once, at the end
5. If any service raises, `__aexit__` rolls back the entire transaction

## Consequences

### Positive

- **Atomicity**: all changes across services commit or rollback together
- **No distributed transactions**: no 2PC, no saga pattern needed
- **Visibility**: services see each other's uncommitted changes within the same transaction
- **Simple mental model**: "one request = one transaction"
- **Rollback is automatic**: exception in any service rolls back everything

### Negative

- **Coupled lifecycle**: services cannot operate independently (they share transaction state)
- **Long transactions**: complex requests hold a connection for the entire duration
- **No partial commit**: cannot commit currency changes while rolling back quest changes

The coupling is intentional — cross-module operations must be atomic.

## Alternatives Considered

### Alternative A: Session per service

Each service creates its own session from the pool.

Why rejected: loses atomicity. If `CurrencyService.credit()` succeeds but `QuestService.complete()` fails afterward, the currency change is committed but the quest is not. Compensating transactions are complex and error-prone.

### Alternative B: Unit of Work pattern with explicit transaction coordinator

Create a `UnitOfWork` class that manages the session and provides service factories.

Why rejected: adds abstraction without benefit. The route handler already serves as the composition root. FastAPI's `async with` block provides the same lifecycle management with less code.

### Alternative C: Database-level savepoints for partial isolation

Use `begin_nested()` per service call to create savepoints.

Why rejected for the general case: savepoints add overhead and are only useful when partial failure is acceptable (e.g., batch processing). For request-scoped operations, all-or-nothing semantics are correct.

Savepoints are used in specific cases — see [transactions-and-sessions.md](../transactions-and-sessions.md) for the auction settlement example.
