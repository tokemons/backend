# ADR-015: Stat Recalculation Strategy

**Status**: Proposed
**Date**: 2026-02-14

## Context

Creature stats (HP, Attack, Defense, etc.) are computed values stored in the `player_creatures` table ([ADR-004](004-computed-stats-storage.md)). The formula is:

```
stat = ((2 * base + IV + EV/4) * level / 100 + 5) * nature_modifier
```

Stats must be recalculated when:
- Creature levels up
- Creature evolves (base stats change)
- EV values change (from battle rewards)
- Held item changes (if item modifies stats)

Currently, recalculation is enforced **by convention**: developers must call `recalculate_stats()` in every service method that modifies stat-affecting fields. This is fragile — a new developer adding an EV training endpoint might forget to recalculate.

## Decision

Migrate to **event-driven recalculation** using the in-process event bus.

### Phase 1: Document the convention (immediate)

Add a `@requires_stat_recalculation` marker comment to every service method that modifies stat-affecting fields. This makes the convention explicit and searchable.

### Phase 2: Event-driven recalculation (with event bus)

Introduce a `CreatureStatsChanged` event:

```python
@dataclass(frozen=True)
class CreatureStatsChanged:
    creature_id: UUID
    character_id: UUID
    reason: str  # "level_up", "evolution", "ev_change", "held_item"
```

Service methods emit this event after modifying stat-affecting fields:

```python
async def level_up(self, creature_id: UUID) -> None:
    creature = await self._repo.get(creature_id)
    creature.level += 1
    await self._session.flush()

    await self._event_bus.emit(
        CreatureStatsChanged(creature_id=creature.id, character_id=creature.owner_character_id, reason="level_up"),
        self._session,
    )
```

A single handler performs the recalculation:

```python
async def handle_stats_changed(event: CreatureStatsChanged, session: AsyncSession) -> None:
    service = PlayerCreatureService(session)
    await service.recalculate_stats(event.creature_id)
```

## Consequences

### Positive

- Single point of recalculation — impossible to forget
- New stat-affecting operations only need to emit the event
- Recalculation runs in the same transaction as the triggering change
- Audit trail: the `reason` field documents why stats changed

### Negative

- Extra event emission overhead (negligible: in-process, same transaction)
- Requires event bus to be available in services (dependency)
- If an operation modifies multiple creatures, emits multiple events (can batch if needed)

## Alternatives Considered

### Alternative A: Recalculate on read (no storage)

Don't store computed stats; calculate from base stats + IVs + EVs + level + nature on every read.

Why rejected: see [ADR-004](004-computed-stats-storage.md). Stats are read far more often than updated. Storing eliminates repeated computation and enables database-level sorting/filtering.

### Alternative B: SQLAlchemy ORM events (`before_flush`)

Use SQLAlchemy event hooks to detect changes to stat-affecting columns and auto-recalculate.

Why rejected: ORM events are difficult to test, opaque to developers reading the service code, and couple business logic to the ORM layer. Explicit event emission is clearer and testable.

### Alternative C: Database triggers

Create PostgreSQL triggers that recalculate stats when `level`, `ev_*`, or `species_id` columns change.

Why rejected: moves business logic into the database, making it harder to test, version, and debug. The stat formula depends on data from multiple tables (species base stats, nature modifiers), requiring complex SQL.
