# Event System

The event system enables decoupled cross-module communication within a single database transaction. Use it when an action in one module must trigger side effects in other modules without creating direct imports between them.

## Purpose

A battle ends. Quest progress must update. A challenge status must change. Without events, `BattleService` would import `QuestTriggerService` and `BattleChallengeRepository` directly. The event bus removes that coupling. The battle module emits a `BattleCompleted` event. Handlers in other modules react to it independently.

All handlers run in the same `AsyncSession`. One `session.commit()` in the router persists everything -- or rolls back everything on failure.

## EventBus API

```python
# src/core/events/bus.py

type EventHandler[E] = Callable[[E, AsyncSession], Coroutine[Any, Any, None]]

class EventBus:
    def subscribe[E](self, event_type: type[E], handler: EventHandler[E]) -> None:
        """Register a handler for an event type."""

    async def emit[E](self, event: E, session: AsyncSession) -> None:
        """Emit an event. All handlers run in the same session/transaction."""
```

Two methods, nothing else.

`subscribe` maps an event type to a handler function. Multiple handlers can subscribe to the same event type. They execute in registration order.

`emit` looks up all handlers for the event's type and calls them sequentially, passing the same `session`. If a handler raises, the exception propagates immediately. No remaining handlers execute.

## Event Catalog

All events are frozen dataclasses defined in `src/core/events/events.py`. Every field is typed.

### Game Events

| Event | Fields | Emitted when |
|-------|--------|-------------|
| `CreatureCaptured` | `character_id`, `creature_id`, `species_id`, `map_id`, `is_shiny` | Player captures a wild creature |
| `CreatureDefeated` | `character_id`, `creature_id`, `species_id`, `battle_id` | Creature is defeated in battle |
| `CreatureLevelUp` | `character_id`, `creature_id`, `species_id`, `old_level`, `new_level` | Creature gains a level |
| `CreatureEvolved` | `character_id`, `creature_id`, `from_species_id`, `to_species_id` | Creature evolves to a new species |
| `CreatureStatsChanged` | `creature_id`, `character_id`, `reason` | Creature stats recalculated |

### Battle Events

| Event | Fields | Emitted when |
|-------|--------|-------------|
| `BattleCompleted` | `battle_id`, `winner_character_id`, `loser_character_id`, `battle_type` | Any battle ends with a result |
| `PvPBattleWon` | `character_id`, `opponent_character_id`, `battle_id` | Player wins a PvP battle |
| `TrainerDefeated` | `character_id`, `npc_id`, `battle_id` | Player defeats an NPC trainer |

### Trade, Map, Item, NPC Events

| Event | Fields | Emitted when |
|-------|--------|-------------|
| `TradeCompleted` | `initiator_character_id`, `partner_character_id`, `trade_id` | Trade between two players completes |
| `ZoneEntered` | `character_id`, `map_id`, `x`, `y` | Character enters a map zone |
| `MapVisited` | `character_id`, `map_id` | Character visits a map |
| `ItemAcquired` | `character_id`, `item_template_id`, `quantity`, `source` | Character receives an item from any source |
| `ItemUsed` | `character_id`, `item_template_id`, `target_creature_id` | Character uses an item |
| `NPCTalkedTo` | `character_id`, `npc_id` | Character talks to an NPC |

### Adding a New Event

Define a frozen dataclass in `src/core/events/events.py`:

```python
@dataclass(frozen=True)
class CreatureTraded:
    character_id: UUID
    creature_id: UUID
    trade_id: UUID
```

All fields use `UUID` or primitive types. The `frozen=True` constraint prevents mutation after creation.

## Handler Registration

```python
# src/core/events/registry.py

def register_event_handlers(event_bus: EventBus) -> None:
    # Quest triggers
    event_bus.subscribe(CreatureCaptured, handle_quest_creature_captured)
    event_bus.subscribe(CreatureDefeated, handle_quest_creature_defeated)
    event_bus.subscribe(CreatureLevelUp, handle_quest_creature_level_up)
    # ...

    # Battle challenge lifecycle
    event_bus.subscribe(BattleCompleted, handle_battle_completed)
```

`register_event_handlers` is the single source of truth for all event wiring. It is called once at application startup in the app factory.

```python
# src/core/asgi.py

def get_app() -> FastAPI:
    event_bus = EventBus()
    register_event_handlers(event_bus)
    # ...
    app.state.event_bus = event_bus
```

The `EventBus` instance lives as a singleton on `app.state`. Services receive it via dependency injection or function arguments.

### Rules for `registry.py`

- One `subscribe` call per handler. No dynamic registration.
- Group subscriptions by module with a comment.
- Import handlers, not services. Handlers are thin wrappers.

## Transactional Integrity

Handlers receive the same `AsyncSession` as the emitter. The router commits once after all work is done.

```
Router
  -> BattleService.resolve_turn(session)
       -> session.flush()  (battle turn)
       -> event_bus.emit(BattleCompleted, session)
            -> handle_quest_creature_defeated(event, session)
                 -> session.flush()  (quest progress)
            -> handle_battle_completed(event, session)
                 -> challenge.status = COMPLETED
  -> session.commit()  # one commit for everything
```

If any handler raises an exception:

1. The exception propagates to the router.
2. The session context manager rolls back the transaction.
3. All changes from all handlers are undone.
4. The router returns an error response.

This guarantees atomicity. Either all side effects persist, or none do.

## Writing a Handler

### Step 1: Define the event

Add a frozen dataclass to `src/core/events/events.py`:

```python
@dataclass(frozen=True)
class CreatureTraded:
    character_id: UUID
    creature_id: UUID
    trade_id: UUID
```

### Step 2: Write the handler function

Create or extend a `handlers.py` file in the consuming module:

```python
# src/modules/quests/handlers.py

async def handle_quest_creature_traded(
    event: CreatureTraded, session: AsyncSession
) -> None:
    conditions = {"creature_id": str(event.creature_id)}
    await process_event(
        session, ["creature_trade"], event.character_id, conditions
    )
```

The handler signature is always `(event: E, session: AsyncSession) -> None`. Keep the handler thin -- delegate logic to a service or repository.

### Step 3: Register the handler

Add a `subscribe` call to `src/core/events/registry.py`:

```python
from src.core.events.events import CreatureTraded
from src.modules.quests.handlers import handle_quest_creature_traded

def register_event_handlers(event_bus: EventBus) -> None:
    # ... existing subscriptions ...
    event_bus.subscribe(CreatureTraded, handle_quest_creature_traded)
```

### Step 4: Emit the event

In the service where the action happens, call `event_bus.emit`:

```python
# src/modules/trades/services.py

await event_bus.emit(
    CreatureTraded(
        character_id=character_id,
        creature_id=creature_id,
        trade_id=trade_id,
    ),
    session,
)
```

Do not call `session.commit()` here. The router handles the commit.

### Real-world example

`ShopService` emits `ItemAcquired` after a purchase. The quest handler picks it up:

```python
# src/modules/economy/services/shop_service.py

await event_bus.emit(
    ItemAcquired(
        character_id=character_id,
        item_template_id=data.item_template_id,
        quantity=data.quantity,
        source="shop",
    ),
    session,
)
```

```python
# src/modules/quests/handlers.py

async def handle_quest_item_acquired(
    event: ItemAcquired, session: AsyncSession
) -> None:
    conditions = {
        "item_template_id": str(event.item_template_id),
        "quantity": str(event.quantity),
    }
    await process_event(
        session, ["item_acquire", "item_collect"],
        event.character_id, conditions,
    )
```

## Events vs Direct Calls

| Scenario | Use | Why |
|----------|-----|-----|
| One caller, one consumer | Direct call | No decoupling needed |
| Sequential steps in one module | Direct call | Clearer control flow |
| Multiple independent consumers | Event bus | Emitter does not know about consumers |
| Multiple sources trigger the same reaction | Event bus | Centralizes the trigger logic |
| Cross-module side effects | Event bus | Avoids circular imports |
| Must happen in the same transaction | Event bus | Shared session guarantees atomicity |
| Can happen later or asynchronously | Neither (use a task queue) | Event bus is synchronous and in-process |

**Rule of thumb:** if you are about to import a service from another module just to call one method as a side effect, use an event instead.

## See Also

- [Architecture: Event System](../../../architecture/event-system.md) -- design principles, scaling considerations, sequence diagrams
- [Architecture: Transactions and Sessions](../../../architecture/transactions-and-sessions.md) -- transaction boundaries, session lifecycle
- [Architecture: Modules](../../../architecture/modules.md) -- module dependency graph, communication patterns
