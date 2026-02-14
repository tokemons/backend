# Wild Encounters

## Overview

Zone-based encounter system on maps. Spawn zones define areas where wild creatures appear. Species are weighted, with time-of-day filtering. Encounter triggers on player movement through spawn zone tiles.

## Domain Entities

### WildSpawnZone

**Table**: `wild_spawn_zones`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| map_id | UUID | FK(maps.id) NOT NULL, indexed |
| x | Integer | NOT NULL |
| y | Integer | NOT NULL |
| width | Integer | default=1 |
| height | Integer | default=1 |
| encounter_chance | Integer | default=10 (0-100%) |
| min_level | Integer | default=1 |
| max_level | Integer | default=5 |
| name | String(100) | nullable |
| is_active | Boolean | default=True |

**Indexes**:
- `ix_wild_spawn_zones_map_position` on (map_id, x, y)

**Relationships**:
- `species` -> list[WildSpawnSpecies] (cascade delete)

### WildSpawnSpecies

**Table**: `wild_spawn_species`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| spawn_zone_id | UUID | FK(wild_spawn_zones.id) NOT NULL, indexed |
| species_id | UUID | FK(creature_species.id) NOT NULL, indexed |
| weight | Integer | default=100 (higher = more common) |
| min_level_override | Integer | nullable |
| max_level_override | Integer | nullable |
| spawn_time_periods | ARRAY(String(20)) | nullable (e.g., ["night", "dusk"]) |

**Constraints**:
- UNIQUE(spawn_zone_id, species_id)

### WildCreatureInstance

**Table**: `wild_creature_instances`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK |
| species_id | UUID | FK(creature_species.id) NOT NULL |
| level | Integer | NOT NULL |
| current_hp | Integer | NOT NULL |
| max_hp | Integer | NOT NULL |
| attack | Integer | NOT NULL |
| defense | Integer | NOT NULL |
| special_attack | Integer | NOT NULL |
| special_defense | Integer | NOT NULL |
| speed | Integer | NOT NULL |
| status | String(20) | default="active" (active, captured, defeated, fled) |
| encounter_battle_id | UUID | FK(battles.id) nullable |

## Business Rules

| ID | Rule |
|----|------|
| BR-WILD-001 | Spawn zone must be within map bounds |
| BR-WILD-002 | Encounter chance 0-100%, roll 1-100 <= encounter_chance triggers encounter |
| BR-WILD-003 | Level range: min >= 1, max >= min, species can override zone defaults |
| BR-WILD-004 | Species weight >= 1, probability = weight / total_weight |
| BR-WILD-005 | spawn_time_periods filter: null = always available, array filters by current time period |
| BR-WILD-006 | Time periods: dawn (06:00-09:59), day (10:00-17:59), dusk (18:00-20:59), night (21:00-05:59) UTC |
| BR-WILD-007 | Wild creature stats: max_hp = base_hp + (level x 5), stat = base_stat + (level x 2) |
| BR-WILD-008 | One species per zone (unique constraint spawn_zone_id, species_id) |

## User Stories

| ID | Story | Notes |
|----|-------|-------|
| US-WILD-001 | As a player, I want to encounter wild creatures while walking | Position-based trigger on spawn zone tiles |
| US-WILD-002 | As a player, I want different creatures at night vs day | Time-of-day filtering on spawn_time_periods |
| US-WILD-003 | As an admin, I want to configure spawn zones on maps | Zone CRUD with admin auth |
| US-WILD-004 | As an admin, I want to add species with weights to zones | Weighted selection configuration |

## API Endpoints

### Spawn Zones

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/v1/wild/spawn-zones/map/{map_id}` | Required | List spawn zones for a map |
| POST | `/v1/wild/spawn-zones` | Admin | Create spawn zone |
| GET | `/v1/wild/spawn-zones/{zone_id}` | Required | Get spawn zone details |
| PATCH | `/v1/wild/spawn-zones/{zone_id}` | Admin | Update spawn zone |
| DELETE | `/v1/wild/spawn-zones/{zone_id}` | Admin | Delete spawn zone |

### Spawn Species

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/v1/wild/spawn-zones/{zone_id}/species` | Admin | Add species to zone |
| PATCH | `/v1/wild/spawn-zones/species/{entry_id}` | Admin | Update species entry |
| DELETE | `/v1/wild/spawn-zones/species/{entry_id}` | Admin | Remove species from zone |

## Dependencies

- **Depends on**: `core-05-maps-world`, `core-03-creature-species`, `core-04-player-creatures`
- **Required by**: `workflow-01-battle-system` (wild battles)

## Implementation Hints

- **Services**: `WildSpawnZoneService`, `WildSpawnSpeciesService`, `WildEncounterService`
- **Encounter flow**:
  1. Player position check against spawn zone bounds
  2. Zone lookup by (map_id, x, y)
  3. Roll encounter chance (1-100 <= encounter_chance)
  4. Filter species by current time period
  5. Weighted random select from eligible species
  6. Roll level within zone/species range
  7. Spawn `WildCreatureInstance` with calculated stats
- **Time system helpers**: `get_current_time_period()`, `get_game_hour()`, `is_daytime()`, `is_nighttime()`
