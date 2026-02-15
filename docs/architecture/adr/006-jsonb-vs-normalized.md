# ADR-006: JSONB vs Normalized Tables

**Status**: Accepted
**Date**: 2026-02-14

## Context

Several data fields in the system contain semi-structured data: collision maps, dialogue conditions, quest prerequisites, battle turn events, spawn time periods, egg inherited moves. The question is whether to store these as JSONB columns or normalize them into separate relational tables.

## Decision

Use JSONB for data that meets **all three** criteria:

1. **Read as a blob** — the application reads the entire value, not individual fields
2. **Variable or complex schema** — the structure varies per record or is deeply nested
3. **Not used in WHERE/JOIN** — the field is never a filter or join key in regular queries

Normalize into separate tables when the data needs:
- `WHERE` clauses or sorting
- `UNIQUE` constraints
- Foreign key references
- Frequent partial updates

### JSONB Fields

| Table | Column | Content | Why JSONB |
|-------|--------|---------|-----------|
| `maps` | `collision_data` | `[[0,1,0],[1,0,1]]` | 2D array; normalizing would mean millions of rows per map |
| `maps` | `access_conditions` | `{"min_level": 30, ...}` | Optional, variable schema per map |
| `map_portals` | `conditions` | `{"min_level": 10, ...}` | Optional portal conditions |
| `abilities` | `effect_metadata` | `{"type": "fire", ...}` | Variable schema per ability type |
| `dialogue_nodes` | `condition` | `{"quest_id": "..."}` | Flexible condition matching |
| `dialogue_choices` | `action` | `{"type": "start_quest", ...}` | Variable action schema |
| `quest_templates` | `prerequisites` | `{"required_quests": [...]}` | Complex AND/OR logic |
| `quest_templates` | `branch_info` | `{"branch_id": "path_a"}` | Optional branching metadata |
| `quest_templates` | `auto_start_trigger` | `{"event_type": "zone_enter"}` | Optional trigger config |
| `quest_steps` | `trigger_conditions` | `{"species_id": "..."}` | Flexible condition matching |
| `battle_turns` | `events` | `[{"type": "damage", ...}]` | Write-once audit log |
| `eggs` | `inherited_moves` | `["tackle", "ember"]` | Small list, read once at hatch |
| `tournaments` | `prizes` | `{"1": 1000, "2": 500}` | Flexible prize config |
| `item_templates` | `item_metadata` | `{"evolution_stone": "fire"}` | Optional per-type metadata |
| `users` | `wallet_addresses` | `["EQ...abc"]` | Variable-length list, rarely queried |
| `creature_species` | `egg_groups` | `["monster", "field"]` | Small list, read-only reference |
| `wild_spawn_species` | `spawn_time_periods` | `["night", "dusk"]` | Small filter list |

### Normalized Instead of JSONB

| Table | Why Normalized |
|-------|---------------|
| `party_slots` | Needs UNIQUE constraint on (character_id, slot) and FK to creature |
| `shop_items` | Needs stock tracking and price overrides per item |
| `wild_spawn_species` | Needs weight-based queries and per-species level overrides |

### Decision Rule

> If a field needs a `WHERE` clause, `UNIQUE` constraint, or FK reference, normalize it. If it's read as a blob, use JSONB.

## Consequences

### Positive

- Avoids millions of rows for spatial data (collision maps)
- Flexible schema for conditions/prerequisites without EAV pattern
- Simpler queries for read-heavy patterns (no JOINs for blob data)
- Write-once audit data (battle turns) stored efficiently

### Negative

- No referential integrity inside JSONB values
- Schema validation must happen at the application layer
- Migrations cannot add/rename JSONB fields automatically
- PostgreSQL JSONB operations are slower than column access for filtered queries

## Alternatives Considered

### Alternative A: Normalize everything

Create relational tables for all structured data.

Why rejected: `collision_data` alone would generate millions of rows per map. `quest_templates.prerequisites` with AND/OR operators would need a recursive table or EAV pattern, both of which are more complex than JSONB.

### Alternative B: Use JSONB everywhere

Store even structured data (party slots, shop items) as JSONB arrays.

Why rejected: loses database-level constraints (UNIQUE, FK), making data integrity application-dependent. Party slots need `UNIQUE(character_id, slot)` enforced atomically.

See also: [ADR-014](014-jsonb-condition-semantics.md) for JSONB condition evaluation semantics.
