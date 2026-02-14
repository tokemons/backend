# Evolution System

## Overview

Creature evolution triggered by level, item use, trading, happiness, or time-of-day. Evolution changes species reference, recalculates all stats preserving HP percentage, and maintains IVs/EVs/nature. Multiple evolution paths possible per species.

## Domain Entities

### EvolutionTrigger

**Table**: `evolution_triggers`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| from_species_id | UUID | FK(creature_species.id) NOT NULL, indexed |
| to_species_id | UUID | FK(creature_species.id) NOT NULL |
| trigger_type | String(20) | NOT NULL (EvolutionTriggerType enum) |
| trigger_value | Integer | nullable (level or happiness threshold) |
| trigger_item_slug | String(50) | nullable (e.g., "fire-stone") |
| time_period | String(20) | nullable ("day" or "night") |

**Constraints**:
- UNIQUE(from_species_id, to_species_id)

**Indexes**:
- `ix_evolution_triggers_from_species` on (from_species_id)

### EvolutionTriggerType enum

`LEVEL`, `ITEM`, `TRADE`, `HAPPINESS`, `TIME_OF_DAY`

## Business Rules

| ID | Rule |
|----|------|
| BR-EVO-001 | One evolution path per species pair (UNIQUE constraint on from_species_id, to_species_id) |
| BR-EVO-002 | LEVEL trigger: creature_level >= trigger_value |
| BR-EVO-003 | ITEM trigger: trigger_item_slug == used_item_slug |
| BR-EVO-004 | TRADE trigger: is_being_traded == True |
| BR-EVO-005 | HAPPINESS trigger: current_happiness >= trigger_value (default 220) |
| BR-EVO-006 | TIME_OF_DAY trigger: happiness >= threshold AND current_time_period matches (e.g., Espeon = day, Umbreon = night) |
| BR-EVO-007 | Stats recalculated with new species base stats, preserving IVs/EVs/nature |
| BR-EVO-008 | HP percentage preserved: (old_hp / old_max) x new_max, rounded |
| BR-EVO-009 | Multiple evolution paths per species supported (e.g., Eevee -> Vaporeon/Jolteon/Flareon/Espeon/Umbreon) |
| BR-EVO-010 | Default happiness evolution threshold: 220 (HAPPINESS_EVOLUTION_THRESHOLD) |
| BR-EVO-011 | Time periods: dawn (06:00-09:59), day (10:00-17:59), dusk (18:00-20:59), night (21:00-05:59) UTC |

## User Stories

| ID | Story | Notes |
|----|-------|-------|
| US-EVO-001 | As a player, I want to see available evolutions for my creature | Shows all paths with current eligibility status |
| US-EVO-002 | As a player, I want to evolve my creature when eligible | Species changes, stats recalculated, IVs/EVs/nature preserved |
| US-EVO-003 | As a player, I want level-up to trigger evolution check | Automatic eligibility check after leveling |
| US-EVO-004 | As a player, I want to use evolution items on my creature | Item-based trigger consumes the item |
| US-EVO-005 | As a player, I want time-of-day based evolutions | Espeon/Umbreon pattern with happiness + time period |

## API Endpoints

| Method | Path | Auth | Description | Response |
|--------|------|------|-------------|----------|
| GET | `/v1/player-creatures/{id}/evolution-options` | Required | Get available evolution paths with eligibility | list[EvolutionOptionDTO] |
| POST | `/v1/player-creatures/{id}/evolve` | Required | Evolve creature (must meet trigger conditions) | EvolutionResultDTO |

## Dependencies

- **Depends on**: `core-03-creature-species`, `core-04-player-creatures`
- **Integration**: Time system for TIME_OF_DAY triggers

## Implementation Hints

- **Service**: `EvolutionService`
- **Trigger helpers**:
  - `check_level_evolution(creature, trigger)` -- level >= trigger_value
  - `check_item_evolution(trigger, item_slug)` -- slug match
  - `check_trade_evolution(trigger)` -- trade context
  - `check_happiness_evolution(creature, trigger)` -- happiness >= threshold
  - `check_time_of_day_evolution(creature, trigger)` -- happiness + time period
- **Stat recalculation** uses `calculate_max_hp()`, `calculate_stat()`, `apply_nature_modifiers()` from creature stat utilities
- **HP preservation formula**:
  ```
  hp_ratio = current_hp / old_max_hp
  new_current_hp = round(hp_ratio * new_max_hp)
  new_current_hp = max(1, new_current_hp)  # At least 1 HP
  ```
- **Evolution result**: Updates `species_id` on `PlayerCreature`, recalculates all six stats + max_hp, preserves IVs, EVs, nature, moves, experience, and friendship
