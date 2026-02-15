# Event System

In-process async event bus for decoupled cross-module communication. See [ADR-003](adr/003-hybrid-event-communication.md) for the hybrid communication decision and [ADR-007](adr/007-in-process-event-bus.md) for why the bus is in-process.

## Overview

```mermaid
graph LR
    subgraph "Emitter (e.g., BattleService)"
        E[emit BattleCompleted]
    end

    subgraph "EventBus"
        D{Dispatch}
    end

    subgraph "Handlers (same transaction)"
        H1[Quest Progress]
        H2[Currency Reward]
        H3[Tournament Update]
    end

    E --> D
    D --> H1
    D --> H2
    D --> H3
```

### Design Principles

1. **Same-transaction**: handlers receive the same `AsyncSession` as the emitter. If any handler fails, the entire transaction rolls back.
2. **In-process**: no external infrastructure. Just Python async calls.
3. **Type-safe**: events are frozen dataclasses with typed fields. Mypy validates handler signatures.
4. **Startup registration**: handlers are registered when the app starts, not dynamically at runtime.

## EventBus API

```python
from dataclasses import dataclass
from typing import Any, Callable, Coroutine
from sqlalchemy.ext.asyncio import AsyncSession

type EventHandler[E] = Callable[[E, AsyncSession], Coroutine[Any, Any, None]]

class EventBus:
    _handlers: dict[type, list[EventHandler]]

    def __init__(self) -> None:
        self._handlers = {}

    def subscribe[E](self, event_type: type[E], handler: EventHandler[E]) -> None:
        """Register a handler for an event type."""
        self._handlers.setdefault(event_type, []).append(handler)

    async def emit[E](self, event: E, session: AsyncSession) -> None:
        """Emit an event. All handlers run in the same session/transaction.

        If any handler raises, the exception propagates and the
        calling code's transaction will roll back.
        """
        handlers = self._handlers.get(type(event), [])
        for handler in handlers:
            await handler(event, session)
```

## Event Catalog

### Game Events

```python
@dataclass(frozen=True)
class CreatureCaptured:
    character_id: UUID
    creature_id: UUID
    species_id: UUID
    map_id: UUID | None
    is_shiny: bool

@dataclass(frozen=True)
class CreatureDefeated:
    character_id: UUID
    creature_id: UUID
    species_id: UUID
    battle_id: UUID

@dataclass(frozen=True)
class CreatureLevelUp:
    character_id: UUID
    creature_id: UUID
    species_id: UUID
    old_level: int
    new_level: int

@dataclass(frozen=True)
class CreatureEvolved:
    character_id: UUID
    creature_id: UUID
    from_species_id: UUID
    to_species_id: UUID

@dataclass(frozen=True)
class BattleCompleted:
    battle_id: UUID
    winner_character_id: UUID
    loser_character_id: UUID
    battle_type: str  # "pvp", "pve", "wild"

@dataclass(frozen=True)
class PvPBattleWon:
    character_id: UUID
    opponent_character_id: UUID
    battle_id: UUID

@dataclass(frozen=True)
class TrainerDefeated:
    character_id: UUID
    npc_id: UUID
    battle_id: UUID

@dataclass(frozen=True)
class TradeCompleted:
    initiator_character_id: UUID
    partner_character_id: UUID
    trade_id: UUID
```

### Map Events

```python
@dataclass(frozen=True)
class ZoneEntered:
    character_id: UUID
    map_id: UUID
    x: int
    y: int

@dataclass(frozen=True)
class MapVisited:
    character_id: UUID
    map_id: UUID
```

### Item Events

```python
@dataclass(frozen=True)
class ItemAcquired:
    character_id: UUID
    item_template_id: UUID
    quantity: int
    source: str  # "shop", "quest", "trade", "drop"

@dataclass(frozen=True)
class ItemUsed:
    character_id: UUID
    item_template_id: UUID
    target_creature_id: UUID | None
```

### NPC Events

```python
@dataclass(frozen=True)
class NPCTalkedTo:
    character_id: UUID
    npc_id: UUID
```

### Stat Events (proposed — see [ADR-015](adr/015-stat-recalculation.md))

```python
@dataclass(frozen=True)
class CreatureStatsChanged:
    creature_id: UUID
    character_id: UUID
    reason: str  # "level_up", "evolution", "ev_change", "held_item"
```

## Handler Registration

Handlers are registered at application startup in the app factory:

```python
# src/core/events/registry.py

def register_event_handlers(event_bus: EventBus) -> None:
    """Register all event handlers at startup."""

    # Quest triggers
    event_bus.subscribe(CreatureCaptured, handle_quest_creature_captured)
    event_bus.subscribe(CreatureDefeated, handle_quest_creature_defeated)
    event_bus.subscribe(CreatureLevelUp, handle_quest_creature_level_up)
    event_bus.subscribe(BattleCompleted, handle_quest_battle_completed)
    event_bus.subscribe(PvPBattleWon, handle_quest_pvp_win)
    event_bus.subscribe(TrainerDefeated, handle_quest_trainer_defeated)
    event_bus.subscribe(TradeCompleted, handle_quest_trade_completed)
    event_bus.subscribe(ZoneEntered, handle_quest_zone_entered)
    event_bus.subscribe(MapVisited, handle_quest_map_visited)
    event_bus.subscribe(ItemAcquired, handle_quest_item_acquired)
    event_bus.subscribe(ItemUsed, handle_quest_item_used)
    event_bus.subscribe(NPCTalkedTo, handle_quest_npc_talked)

    # Currency rewards
    event_bus.subscribe(PvPBattleWon, handle_pvp_victory_reward)
    event_bus.subscribe(BattleCompleted, handle_pve_completion_reward)

    # Tournament integration
    event_bus.subscribe(BattleCompleted, handle_tournament_battle_result)
```

### EventBus Lifecycle

```python
# src/core/asgi.py
def get_app() -> FastAPIWrapper:
    container = Container()

    event_bus = EventBus()
    register_event_handlers(event_bus)

    container.event_bus = providers.Object(event_bus)

    app = FastAPIWrapper(...)
    app.container = container
    ...
```

The EventBus is a singleton, created once at startup and shared across all requests via the DI container.

## Transactional Integrity

### Same Session, Same Transaction

```mermaid
sequenceDiagram
    participant R as Route Handler
    participant BS as BattleService
    participant EB as EventBus
    participant QH as Quest Handler
    participant CH as Currency Handler
    participant TH as Tournament Handler
    participant DB as PostgreSQL

    R->>R: async with session
    R->>BS: battle_service.resolve_turn()
    BS->>DB: flush (battle_turn)

    BS->>EB: emit(BattleCompleted, session)
    EB->>QH: handle_quest_battle_completed(event, session)
    QH->>DB: flush (quest progress)
    EB->>CH: handle_pve_completion_reward(event, session)
    CH->>DB: flush (currency transaction)
    EB->>TH: handle_tournament_battle_result(event, session)
    TH->>DB: flush (tournament match)

    R->>DB: session.commit()
    Note over R,DB: One commit for everything
```

### Error Handling

If a handler raises an exception:

1. The exception propagates to the route handler
2. The `async with` block exits with an exception
3. `AsyncSession.__aexit__` rolls back the transaction
4. **All** changes from **all** handlers are undone
5. The route returns an error response

This guarantees atomicity: either all side effects happen, or none do.

### Handler Implementation Pattern

```python
async def handle_quest_creature_captured(event: CreatureCaptured, session: AsyncSession) -> None:
    """Process quest triggers for creature capture events."""
    trigger_service = QuestTriggerService(session)
    await trigger_service.process_event(
        event_type="creature_capture",
        character_id=event.character_id,
        conditions={"species_id": str(event.species_id)},
    )
```

## Events vs Direct Calls

| Scenario | Use | Rationale |
|----------|-----|-----------|
| Quest completion + grant rewards | Direct call | Single caller, clear dependency |
| Character creation + starting currency | Direct call | Sequential steps, one consumer |
| Creature evolved (update species) | Direct call | Single operation, no listeners |
| Battle completed + quest + currency + tournament | Event bus | Multiple independent listeners |
| Creature captured + quest + daily challenge | Event bus | Cross-cutting concern |
| Item acquired from any source + quest trigger | Event bus | Multiple sources emit same event |

## Scaling Considerations

The in-process event bus works for a single server instance. When scaling to multiple instances:

1. **Same-transaction handlers** continue using the in-process bus (quest progress, currency rewards)
2. **Cross-instance notifications** (e.g., WebSocket messages to users on other servers) should use Redis Pub/Sub alongside the in-process bus
3. The in-process bus is never replaced — it provides transactional guarantees that external message queues cannot

See [ADR-007](adr/007-in-process-event-bus.md) for the full scaling boundary analysis.
