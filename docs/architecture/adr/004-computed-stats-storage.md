# ADR-004: Computed Stats Storage

**Status**: Accepted
**Date**: 2026-02-14

## Context

Creature stats (HP, Attack, Defense, Special Attack, Special Defense, Speed) are computed values that depend on:

- Base stats (from `creature_species`)
- Individual Values (IVs) — random per creature, 0-31
- Effort Values (EVs) — earned through battles, 0-252 per stat, 510 total
- Level — 1-100
- Nature — ±10% modifier on specific stats

The formula: `stat = ((2 * base + IV + EV/4) * level / 100 + 5) * nature_modifier`

HP uses a slightly different formula: `hp = (2 * base + IV + EV/4) * level / 100 + level + 10`

Stats are needed:
- Every battle turn (damage calculation, speed comparison)
- Party view (displaying creature stats)
- Sorting/filtering ("show strongest creatures")
- Evolution checks (some evolutions depend on stat thresholds)

## Decision

**Store computed stats** in the `player_creatures` table (`max_hp`, `attack`, `defense`, `special_attack`, `special_defense`, `speed`). Recalculate on every stat-affecting mutation.

### Recalculation Triggers

| Trigger | What Changes |
|---------|-------------|
| Level up | All stats |
| Evolution | All stats (base stats change) |
| EV gain (from battle) | Affected stat only |
| Held item change | Conditionally (if item modifies stats) |

See [ADR-015](015-stat-recalculation.md) for the proposed event-driven recalculation strategy.

## Consequences

### Positive

- **Read performance**: stats are pre-computed, no formula evaluation on every read
- **Database queries**: can `ORDER BY attack DESC`, `WHERE speed > 100` directly
- **No JOINs**: no need to JOIN with `creature_species` for base stats on every creature read
- **Deterministic**: same inputs always produce the same output, so stored value is always correct if recalculated on mutation

### Negative

- **Must recalculate on every mutation**: forgetting to recalculate creates stale data
- **Storage cost**: 6 extra integer columns per creature (negligible)
- **Denormalization**: computed values derived from other columns — a classic denormalization trade-off

## Alternatives Considered

### Alternative A: Calculate on every read

Don't store stats; compute from base + IVs + EVs + level + nature on every access.

Why rejected:
- Stats are read far more often than updated (every battle turn, every party view)
- The formula requires JOINing with `creature_species` for base stats
- Cannot sort/filter by computed stats at the database level
- Repeated computation for the same unchanged values is wasteful

### Alternative B: Database generated columns

Use PostgreSQL generated columns: `attack INTEGER GENERATED ALWAYS AS (...)`.

Why rejected: generated columns cannot reference columns from other tables (`creature_species.base_attack`). A DB function could bridge this, but it adds complexity and couples business logic to SQL.

### Alternative C: Materialized view

Create a materialized view that pre-joins creatures with species and computes stats.

Why rejected: materialized views must be refreshed explicitly. The refresh timing problem is the same as manual recalculation, but with more infrastructure overhead.
