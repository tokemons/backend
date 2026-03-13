# Creature Species

## Overview

Reference data for all creature species in the game. Each species defines base stats, types, catch rate, egg groups, sprites, abilities, and nature modifiers. This module also contains the stat calculation formulas, evolution triggers, and the type effectiveness chart. Sprites are stored on S3/CDN rather than computed from external URLs. Write access is admin-only; all users can read species data.

## Domain Entities

### CreatureSpecies
**Table**: `creature_species`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique species identifier |
| slug | String(50) | UNIQUE, indexed | URL-friendly identifier (e.g., "bulbasaur") |
| name | String(100) | NOT NULL | Display name |
| tokedex_number | Integer | UNIQUE, indexed | National tokedex number |
| description | Text | nullable | Flavor text description |
| base_hp | Integer | NOT NULL | Base HP stat |
| base_attack | Integer | NOT NULL | Base Attack stat |
| base_defense | Integer | NOT NULL | Base Defense stat |
| base_special_attack | Integer | NOT NULL | Base Special Attack stat |
| base_special_defense | Integer | NOT NULL | Base Special Defense stat |
| base_speed | Integer | NOT NULL | Base Speed stat |
| base_experience_yield | Integer | NOT NULL | Base EXP given when defeated |
| ev_yield_hp | Integer | default=0 | HP effort value yield |
| ev_yield_attack | Integer | default=0 | Attack effort value yield |
| ev_yield_defense | Integer | default=0 | Defense effort value yield |
| ev_yield_special_attack | Integer | default=0 | Special Attack effort value yield |
| ev_yield_special_defense | Integer | default=0 | Special Defense effort value yield |
| ev_yield_speed | Integer | default=0 | Speed effort value yield |
| primary_type | String(20) | NOT NULL | Primary elemental type |
| secondary_type | String(20) | nullable | Secondary elemental type (if dual-type) |
| catch_rate | Integer | default=128 | Catch rate on 0-255 scale |
| egg_groups | JSONB | default=[] | List of egg group identifiers for breeding |
| gender_ratio | Integer | nullable | Percentage male (-1 for genderless) |
| hatch_steps | Integer | default=5000 | Steps required to hatch from egg |
| sprite_front | String(500) | nullable | S3/CDN URL for front sprite |
| sprite_back | String(500) | nullable | S3/CDN URL for back sprite |
| sprite_front_shiny | String(500) | nullable | S3/CDN URL for front shiny sprite |
| sprite_back_shiny | String(500) | nullable | S3/CDN URL for back shiny sprite |
| created_at | DateTime | NOT NULL | Record creation timestamp |
| updated_at | DateTime | NOT NULL | Last update timestamp |

### Ability
**Table**: `abilities`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique ability identifier |
| slug | String(50) | UNIQUE, indexed | URL-friendly identifier |
| name | String(100) | NOT NULL | Display name |
| description | Text | NOT NULL | Effect description |
| effect_type | String(50) | NOT NULL | AbilityEffectType enum value |
| effect_value | Integer | NOT NULL | Numeric effect magnitude |
| effect_metadata | JSONB | nullable | Additional effect configuration |

### CreatureType
**Enum**: 18 elemental types

| Value | Value | Value |
|-------|-------|-------|
| normal | fire | water |
| electric | grass | ice |
| fighting | poison | ground |
| flying | psychic | bug |
| rock | ghost | dragon |
| dark | steel | fairy |

### AbilityEffectType
**Enum**: Ability effect categories

| Value | Description |
|-------|-------------|
| low_hp_type_boost | Boost type damage at low HP (e.g., Blaze, Torrent, Overgrow) |
| type_immunity | Immunity to a specific type (e.g., Levitate, Water Absorb) |
| on_entry_stat_change | Stat change on battle entry (e.g., Intimidate) |
| weather_speed_boost | Double speed in specific weather |
| contact_damage | Damage attacker on contact moves |
| status_immunity | Immunity to specific status effects |
| stat_boost | Passive stat multiplier |

### Nature System

25 natures total: 5 neutral (no stat change) and 20 with modifiers.

| Modifier | Value | Notes |
|----------|-------|-------|
| Boost | 1.1 (+10%) | Applied to one stat |
| Drop | 0.9 (-10%) | Applied to another stat |
| Neutral | 1.0 | Both boost and drop on same stat, or neutral nature |

HP is never affected by nature modifiers.

### Stat Formulas (Gen III+)

| Formula | Expression |
|---------|------------|
| Regular stat | ((2 x base + IV + EV/4) x level / 100 + 5) x nature_modifier |
| Max HP | (2 x base_hp + IV + EV/4) x level / 100 + level + 10 |
| EXP to next level | level^2 x 100 |
| EXP from battle | base_exp_yield + (loser_level x 10) |

### Sprite Storage

Sprites stored on S3/CDN. URL pattern configurable via `SPRITES__BASE_URL` env var.

| Sprite | DB Field |
|--------|----------|
| front | `sprite_front` |
| back | `sprite_back` |
| front_shiny | `sprite_front_shiny` |
| back_shiny | `sprite_back_shiny` |

**Migration**: A one-time migration script is needed to download sprites from PokeAPI GitHub and upload them to S3/CDN, then update all `creature_species` rows with the new URLs.

## Business Rules

| ID | Rule |
|----|------|
| BR-SPEC-001 | Species slug must be unique |
| BR-SPEC-002 | Tokedex number must be unique |
| BR-SPEC-003 | All base stats must be positive integers |
| BR-SPEC-004 | Catch rate range 0-255 (MAX_CATCH_RATE=255) |
| BR-SPEC-005 | Nature modifiers: +10% boost, -10% drop, HP never affected by nature |
| BR-SPEC-006 | Sprite URLs stored in DB fields (S3/CDN), not computed from external sources |
| BR-SPEC-007 | 18 creature types with full type effectiveness chart (super effective, not very effective, immune) |
| BR-SPEC-008 | Abilities define passive effects triggered at various battle phases (entry, damage calc, end of turn) |
| BR-SPEC-009 | Each species can have up to 3 ability slots (primary, secondary, hidden) — see [core-09](core-09-creature-abilities.md) BR-ABL-001..006 |
| BR-SPEC-010 | Species learnset defines which moves a species can learn, by which method and at what level — see [core-09](core-09-creature-abilities.md) BR-ABL-007..011 |

## User Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| US-SPEC-001 | As a player, I want to browse all creature species so that I can learn about available creatures | Paginated list returned with sprites and basic info |
| US-SPEC-002 | As a player, I want to view a creature's base stats, types, and abilities so that I can plan my team | Full species detail including all stats, types, abilities, egg groups |
| US-SPEC-003 | As an admin, I want to create and update species data so that I can manage the creature database | Full CRUD with validation on all fields |
| US-SPEC-004 | As a player, I want to see starter creature info so that I can make an informed choice | Starters endpoint returns species details for configured starter creatures |

## API Endpoints

| Method | Path | Auth | Description | Request | Response |
|--------|------|------|-------------|---------|----------|
| GET | `/v1/creatures/species` | Optional | List all species with pagination | limit, offset query params | PaginatedResponse[CreatureSpeciesReadDTO] |
| GET | `/v1/creatures/species/{id}` | Optional | Get species by UUID | - | CreatureSpeciesReadDTO |
| GET | `/v1/creatures/species/slug/{slug}` | Optional | Get species by slug | - | CreatureSpeciesReadDTO |
| POST | `/v1/creatures/species` | Admin | Create a new species | CreatureSpeciesCreateDTO | CreatureSpeciesReadDTO (201) |
| PATCH | `/v1/creatures/species/{id}` | Admin | Update an existing species | CreatureSpeciesUpdateDTO | CreatureSpeciesReadDTO |
| DELETE | `/v1/creatures/species/{id}` | Admin | Delete a species | - | 204 No Content |
| GET | `/v1/creatures/species/{species_id}/abilities` | Optional | Get species ability pool | - | list[SpeciesAbilityPoolReadDTO] |
| POST | `/v1/creatures/species/{species_id}/abilities` | Admin | Add ability to species pool | SpeciesAbilityPoolCreateDTO | SpeciesAbilityPoolReadDTO (201) |
| DELETE | `/v1/creatures/species/{species_id}/abilities/{ability_id}` | Admin | Remove ability from pool | - | 204 No Content |
| GET | `/v1/creatures/species/{species_id}/learnset` | Optional | Get species learnset | - | list[SpeciesLearnsetReadDTO] |
| POST | `/v1/creatures/species/{species_id}/learnset` | Admin | Add move to learnset | SpeciesLearnsetCreateDTO | SpeciesLearnsetReadDTO (201) |
| POST | `/v1/creatures/species/{species_id}/learnset/batch` | Admin | Batch add moves to learnset | list[SpeciesLearnsetCreateDTO] | list[SpeciesLearnsetReadDTO] (201) |
| DELETE | `/v1/creatures/species/{species_id}/learnset/{entry_id}` | Admin | Remove entry from learnset | - | 204 No Content |

> Species ability pool and learnset endpoints are fully specified in [core-09-creature-abilities.md](core-09-creature-abilities.md).

## Dependencies

- Depends on: none (reference data module)
- Required by: core-04-player-creatures, core-09-creature-abilities, workflow-01-battle-system, workflow-02-wild-encounters, workflow-04-evolution, workflow-05-breeding

## Implementation Hints

- Sprite storage: S3/CDN with base URL configurable via `SPRITES__BASE_URL` env var
- Natures are defined as a static lookup table (not a database table)
- Type effectiveness chart used by the battle system for damage calculation multipliers
- Evolution triggers reference species IDs
