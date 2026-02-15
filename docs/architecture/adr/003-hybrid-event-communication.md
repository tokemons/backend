# ADR-003: Hybrid Event Communication

**Status**: Accepted
**Date**: 2026-02-14

## Context

Game actions trigger side effects across multiple modules. For example, catching a creature should advance quest progress, update daily challenges, and potentially trigger achievements. Two pure approaches exist:

1. **Always direct calls**: the emitting module explicitly calls every consumer
2. **Always event bus**: all cross-module communication goes through an event bus

Neither pure approach fits well. Direct calls create tight coupling when many modules react to the same event. A pure event bus adds indirection where a simple 1:1 call is clearer.

## Decision

Use a **hybrid** approach:

- **Direct service calls** for clear 1:1 dependencies where the caller knows exactly one consumer
- **Event bus** for 1:N fan-out where multiple independent modules react to the same event

### When to Use Direct Calls

| Pattern | Example |
|---------|---------|
| Sequential setup | Character creation → starting currency |
| Coordinated write | Quest completion → grant rewards |
| Single known consumer | Evolution → update species_id |

### When to Use Event Bus

| Pattern | Example |
|---------|---------|
| 1:N fan-out | Creature captured → quest progress + daily challenge + achievement |
| Cross-cutting concern | Battle completed → quest trigger + currency reward + tournament advancement |
| New consumer without modifying emitter | Adding analytics listener to existing events |

## Consequences

### Positive

- Direct calls are simpler when there's exactly one consumer
- Event bus enables loose coupling for multi-consumer scenarios
- Adding a new listener doesn't require modifying the emitter module
- Same-transaction integrity for both patterns (event handlers share session)

### Negative

- Developers must choose which pattern to use for each interaction
- Event bus makes the flow less explicit (requires checking handler registrations)
- No compile-time guarantee that all events have at least one handler

## Alternatives Considered

### Alternative A: Always direct calls

Every cross-module interaction is an explicit service call.

Why rejected: creates tight coupling. Adding a new side effect (e.g., "log analytics on creature capture") requires modifying the emitting service. With 15 modules, this becomes a maintenance burden.

### Alternative B: Always event bus

All cross-module communication goes through events, including 1:1 calls.

Why rejected: over-abstraction. Character creation → currency setup is a sequential dependency with one consumer. Routing it through an event bus adds indirection without benefit, makes the flow harder to trace, and loses the explicit dependency in the code.

See also: [ADR-007](007-in-process-event-bus.md) for why the event bus is in-process.
