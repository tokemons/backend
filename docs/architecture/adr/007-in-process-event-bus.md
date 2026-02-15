# ADR-007: In-Process Event Bus

**Status**: Accepted
**Date**: 2026-02-14

## Context

The hybrid communication pattern ([ADR-003](003-hybrid-event-communication.md)) requires an event bus for 1:N fan-out. The question is whether to use an in-process async event bus or an external message queue (Redis Pub/Sub, RabbitMQ, Kafka).

## Decision

Use an **in-process async event bus** — Python `await` calls within the same process and the same database transaction.

```python
class EventBus:
    _handlers: dict[type, list[EventHandler]]

    async def emit[E](self, event: E, session: AsyncSession) -> None:
        handlers = self._handlers.get(type(event), [])
        for handler in handlers:
            await handler(event, session)
```

### Scaling Boundary

When the system scales to multiple server instances, **some** events will need external delivery. Specifically, WebSocket notifications to users connected to other server instances would need Redis Pub/Sub.

At that point, add Redis Pub/Sub **alongside** (not replacing) the in-process bus:
- In-process bus continues to handle same-transaction handlers (quest progress, currency rewards)
- Redis Pub/Sub handles cross-instance WebSocket notifications

## Consequences

### Positive

- **Transactional integrity**: handlers run in the same DB transaction as the emitter — all succeed or all roll back
- **No infrastructure overhead**: no external service to deploy, configure, or monitor
- **Simple debugging**: stack traces show the full call chain from emitter through all handlers
- **Low latency**: no serialization/deserialization, no network hop
- **Type safety**: events are Python dataclasses checked by mypy

### Negative

- **Single-instance only**: handlers run only on the server that emitted the event
- **Blocking**: a slow handler blocks the emitter's request (mitigated by keeping handlers fast)
- **No retry**: if a handler fails, the entire transaction rolls back (no dead letter queue)
- **No persistence**: events are not stored; if the server crashes mid-handler, the event is lost (but the transaction also rolls back, so state is consistent)

## Alternatives Considered

### Alternative A: Redis Pub/Sub

Use Redis as a message broker for all cross-module events.

Why rejected:
- Handlers cannot participate in the emitter's database transaction
- Requires event serialization and schema management
- Adds Redis as an infrastructure dependency with operational overhead
- Eventual consistency between DB writes and event handlers
- Current scale (single-server) doesn't benefit from distribution

### Alternative B: RabbitMQ / Kafka

Use a dedicated message queue with guaranteed delivery.

Why rejected: same transaction boundary issue as Redis, plus significantly more infrastructure complexity. Appropriate for systems with separate microservices, not a monolithic application.

### Alternative C: PostgreSQL LISTEN/NOTIFY

Use PostgreSQL's built-in notification mechanism.

Why rejected: LISTEN/NOTIFY operates outside the transaction (notifications are sent after commit). This breaks the requirement for same-transaction handler execution. Also limited to text payloads.

See also: [event-system.md](../event-system.md) for the event catalog and handler registration.
