# Creature Abilities & Moves

## Overview

Two subsystems for creature combat capabilities: **passive abilities** (one per creature, up to 3 slots per species) and **active moves** (up to 4 equipped per creature, learned from species learnset). Abilities provide passive effects triggered during battle phases. Moves are active attacks/actions used during battle turns with PP (Power Points) resource management.

This spec introduces 5 new tables (`species_ability_pool`, `moves`, `species_learnset`, `creature_moves`, `creature_unlocked_moves`) and 4 new enums (`MoveCategory`, `MoveEffectType`, `LearnMethod`, `UnlockedMoveStatus`).

## Domain Entities

### SpeciesAbilityPool
**Table**: `species_ability_pool`

M2M relationship between species and abilities. Each species can have up to 3 ability slots (primary, secondary, hidden).

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique identifier |
| species_id | UUID | FK(creature_species) CASCADE, indexed | Species reference |
| ability_id | UUID | FK(abilities) CASCADE | Passive ability reference |
| slot | Integer | NOT NULL, CHECK(0-2) | 0=primary, 1=secondary, 2=hidden |
| is_hidden | Boolean | NOT NULL, default=false | true only for slot 2 |

**Unique constraints**: UNIQUE(species_id, slot), UNIQUE(species_id, ability_id)

### Move
**Table**: `moves`

Reference table for active attacks and actions used in battle.

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique move identifier |
| slug | String(100) | UNIQUE, indexed | URL-friendly identifier (e.g. "thunderbolt") |
| name | String(100) | NOT NULL | Display name |
| description | Text | NOT NULL | Effect description |
| move_type | CreatureType (enum) | NOT NULL | Elemental type (fire, water, etc.) |
| category | MoveCategory (enum) | NOT NULL | physical / special / status |
| power | Integer | nullable | Damage power; null for status moves |
| accuracy | Integer | NOT NULL, CHECK(1-100) | Hit chance percentage |
| pp | Integer | NOT NULL, CHECK(>=1) | Base Power Points |
| priority | Integer | default=0 | Move priority (-6 to +6) |
| effect_type | MoveEffectType (enum) | nullable | Additional effect category |
| effect_chance | Integer | nullable, CHECK(0-100) | Probability of additional effect |
| effect_metadata | JSONB | nullable | Additional effect configuration |
| created_at | DateTime | NOT NULL | Record creation timestamp |
| updated_at | DateTime | NOT NULL | Last update timestamp |

### SpeciesLearnset
**Table**: `species_learnset`

M2M relationship defining which moves a species can learn, at what level, and by which method.

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique identifier |
| species_id | UUID | FK(creature_species) CASCADE, indexed | Species reference |
| move_id | UUID | FK(moves) CASCADE, indexed | Move reference |
| learn_method | LearnMethod (enum) | NOT NULL | How the move is learned |
| level_required | Integer | nullable, CHECK(>=1) | Required level (only for level_up) |

**Unique constraint**: UNIQUE(species_id, move_id, learn_method)

### CreatureMove
**Table**: `creature_moves`

Equipped (active) moves on a specific creature instance. Maximum 4 slots.

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique identifier |
| creature_id | UUID | FK(player_creatures) CASCADE, indexed | Creature instance |
| move_id | UUID | FK(moves) RESTRICT | Equipped move |
| slot | Integer | NOT NULL, CHECK(0-3) | Move slot position |
| current_pp | Integer | NOT NULL | Remaining Power Points |
| max_pp | Integer | NOT NULL | Maximum Power Points |

**Unique constraints**: UNIQUE(creature_id, slot), UNIQUE(creature_id, move_id)

### CreatureUnlockedMove
**Table**: `creature_unlocked_moves`

Tracks each unlock event for a creature's moves. When a move is learned (equipped), the unlock record is consumed (status → learned). A move can be unlocked again later via new events.

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique identifier |
| creature_id | UUID | FK(player_creatures) CASCADE, indexed | Creature instance |
| move_id | UUID | FK(moves) RESTRICT | Unlocked move |
| status | UnlockedMoveStatus (enum) | NOT NULL, default=unlocked | unlocked / learned |
| unlocked_at_level | Integer | NOT NULL | Level at which the move was unlocked |
| created_at | DateTime | NOT NULL | Record creation timestamp |

**No UNIQUE(creature_id, move_id)** — the same move can have multiple unlock records (different unlock events).

**Index**: Composite index on `(creature_id, status)` for fast available-moves queries.

### MoveCategory
**Enum**: Move damage categories

| Value | Description |
|-------|-------------|
| physical | Uses Attack vs Defense |
| special | Uses Special Attack vs Special Defense |
| status | No direct damage; applies effects |

### MoveEffectType
**Enum**: Additional move effect categories

| Value | Description |
|-------|-------------|
| stat_change | Modify target/self stats |
| status_inflict | Apply status condition (burn, paralysis, etc.) |
| heal | Restore HP |
| weather_set | Set weather condition |
| flinch | Cause target to flinch |
| recoil | Self-damage proportional to damage dealt |
| multi_hit | Hit 2-5 times per turn |

### LearnMethod
**Enum**: How a move can be learned

| Value | Description |
|-------|-------------|
| level_up | Learned by reaching a specific level |
| egg | Inherited through breeding |
| tutor | Taught by a move tutor NPC |
| tm | Taught by a Technical Machine item |

### UnlockedMoveStatus
**Enum**: Status of an unlocked move record

| Value | Description |
|-------|-------------|
| unlocked | Available to be learned (equipped) |
| learned | Consumed — move was equipped from this unlock |

## Business Rules

### Species Ability Pool

| ID | Rule |
|----|------|
| BR-ABL-001 | Each species can have up to 3 ability slots: 0 (primary), 1 (secondary), 2 (hidden) |
| BR-ABL-002 | Slot 2 → is_hidden=true; slots 0, 1 → is_hidden=false |
| BR-ABL-003 | A species must have at least slot 0 (primary ability) before creatures of that species can be created |
| BR-ABL-004 | The same ability cannot occupy multiple slots of the same species |
| BR-ABL-005 | When creating a PlayerCreature, ability_id must be validated against the species ability pool |
| BR-ABL-006 | Hidden abilities (slot 2) are only available through breeding or special events |

### Species Learnset

| ID | Rule |
|----|------|
| BR-ABL-007 | Learnset entries are unique per (species_id, move_id, learn_method) |
| BR-ABL-008 | LEVEL_UP method → level_required is mandatory (>=1) |
| BR-ABL-009 | EGG / TUTOR / TM methods → level_required must be null |
| BR-ABL-010 | Multiple moves at the same level are allowed (e.g. starter moves at level 1) |
| BR-ABL-011 | Learnset management is admin-only |

### Creature Moves

| ID | Rule |
|----|------|
| BR-ABL-012 | Maximum MAX_MOVE_SLOTS (4) equipped moves per creature, slots 0-3 |
| BR-ABL-013 | To learn a new move, the creature needs an empty slot or must replace an existing move |
| BR-ABL-014 | A move can only be learned from an unlocked record (status=unlocked in creature_unlocked_moves) |
| BR-ABL-015 | The same move cannot be equipped in multiple slots |
| BR-ABL-016 | On learn: create creature_moves record (current_pp = move.pp), change corresponding creature_unlocked_moves record status → learned (consumed) |
| BR-ABL-017 | On forget: delete from creature_moves; the unlock is NOT restored — move is lost until unlocked again |
| BR-ABL-018 | Restore PP: all equipped moves get current_pp = max_pp |
| BR-ABL-019 | Each attack in battle: current_pp -= 1 |
| BR-ABL-020 | A move with current_pp == 0 cannot be used in battle (fallback: Struggle) |

### Unlocked Moves

| ID | Rule |
|----|------|
| BR-ABL-021 | On level-up: check learnset for moves with level_required <= new_level, create new creature_unlocked_moves records (status=unlocked) for moves that don't already have an unlocked record |
| BR-ABL-022 | The same move can be unlocked again (new record) if the previous unlock was consumed (status=learned) or the move was forgotten. Re-unlock depends on events (level-up, egg, tutor, tm) |
| BR-ABL-023 | Egg moves are recorded as unlocked at hatching |
| BR-ABL-024 | TM/TUTOR moves are unlocked when TM is used or tutor NPC is visited |
| BR-ABL-025 | Level-up NEVER auto-learns moves — it only unlocks them. The player decides which moves to learn |

### Integration

| ID | Rule |
|----|------|
| BR-ABL-026 | On evolution: equipped moves are preserved; the new species' learnset determines future unlocks |
| BR-ABL-027 | In battle: server resolves move data from DB on action submit — `CreatureMoveRepository` validates creature knows the move + PP > 0, `MoveRepository` loads power/type/category for TurnAction. Client sends only `move_id` |
| BR-ABL-028 | Breeding: offspring gets egg-moves as unlocked if the move is in the offspring species' learnset (learn_method=egg) and at least one parent has the move equipped |
| BR-ABL-029 | Available moves endpoint returns creature_unlocked_moves records where status=unlocked |

## User Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| US-ABL-001 | As a player, I want to browse all available moves so that I can learn about combat options | Paginated list with type, category, power, PP; filterable by type |
| US-ABL-002 | As a player, I want to see which abilities my creature's species can have so that I can understand its strengths | Returns list of ability slots (primary, secondary, hidden) with ability details |
| US-ABL-003 | As a player, I want to see my creature's species learnset so that I can plan its move progression | Returns all learnable moves grouped by method and level |
| US-ABL-004 | As a player, I want to see my creature's equipped moves so that I can plan battle strategy | Returns 0-4 moves with current/max PP, power, type, category |
| US-ABL-005 | As a player, I want to see available (unlocked) moves for my creature so that I can decide which to learn | Returns unlocked moves not yet equipped |
| US-ABL-006 | As a player, I want to learn a move for my creature so that I can use it in battle | Move equipped from unlocked pool; unlock consumed; PP initialized |
| US-ABL-007 | As a player, I want to forget a move so that I can make room for a new one | Move removed from equipped; unlock NOT restored |
| US-ABL-008 | As a player, I want to restore PP for my creature's moves at a healing center | All equipped moves get current_pp = max_pp |
| US-ABL-009 | As an admin, I want to manage moves reference data so that I can add new combat abilities | Full CRUD for moves table |
| US-ABL-010 | As an admin, I want to manage species ability pools and learnsets so that I can configure creature capabilities | CRUD for species ability pool; CRUD + batch for species learnset |

## API Endpoints

### Moves CRUD (reference data)

| Method | Path | Auth | Description | Request | Response |
|--------|------|------|-------------|---------|----------|
| GET | `/v1/moves` | Optional | List all moves with pagination | limit, offset query params | PaginatedResponse[MoveReadDTO] |
| GET | `/v1/moves/{id}` | Optional | Get move by UUID | - | MoveReadDTO |
| GET | `/v1/moves/slug/{slug}` | Optional | Get move by slug | - | MoveReadDTO |
| POST | `/v1/moves` | Admin | Create a new move | MoveCreateDTO | MoveReadDTO (201) |
| PATCH | `/v1/moves/{id}` | Admin | Update an existing move | MoveUpdateDTO | MoveReadDTO |
| DELETE | `/v1/moves/{id}` | Admin | Delete a move | - | 204 No Content |

### Species Ability Pool

| Method | Path | Auth | Description | Request | Response |
|--------|------|------|-------------|---------|----------|
| GET | `/v1/creatures/species/{species_id}/abilities` | Optional | Get species ability pool | - | list[SpeciesAbilityPoolReadDTO] |
| POST | `/v1/creatures/species/{species_id}/abilities` | Admin | Add ability to species pool | SpeciesAbilityPoolCreateDTO | SpeciesAbilityPoolReadDTO (201) |
| DELETE | `/v1/creatures/species/{species_id}/abilities/{ability_id}` | Admin | Remove ability from species pool | - | 204 No Content |

### Species Learnset

| Method | Path | Auth | Description | Request | Response |
|--------|------|------|-------------|---------|----------|
| GET | `/v1/creatures/species/{species_id}/learnset` | Optional | Get species learnset | - | list[SpeciesLearnsetReadDTO] |
| POST | `/v1/creatures/species/{species_id}/learnset` | Admin | Add move to learnset | SpeciesLearnsetCreateDTO | SpeciesLearnsetReadDTO (201) |
| POST | `/v1/creatures/species/{species_id}/learnset/batch` | Admin | Batch add moves to learnset | list[SpeciesLearnsetCreateDTO] | list[SpeciesLearnsetReadDTO] (201) |
| DELETE | `/v1/creatures/species/{species_id}/learnset/{entry_id}` | Admin | Remove entry from learnset | - | 204 No Content |

### Creature Moves

| Method | Path | Auth | Description | Request | Response |
|--------|------|------|-------------|---------|----------|
| GET | `/v1/player-creatures/{id}/moves` | Required | Get creature's equipped moves | - | list[CreatureMoveReadDTO] |
| GET | `/v1/player-creatures/{id}/moves/available` | Required | Get unlocked moves available to learn | - | list[CreatureUnlockedMoveReadDTO] |
| POST | `/v1/player-creatures/{id}/moves/learn` | Required | Learn a move from unlocked pool | LearnMoveDTO | CreatureMoveReadDTO (201) |
| DELETE | `/v1/player-creatures/{id}/moves/{slot}` | Required | Forget a move (no unlock restore) | - | 204 No Content |
| POST | `/v1/player-creatures/{id}/moves/restore-pp` | Required | Restore PP for all moves | - | list[CreatureMoveReadDTO] |

## Dependencies

- Depends on: core-03-creature-species (CreatureSpecies, Ability, CreatureType enums), core-04-player-creatures (PlayerCreature)
- Required by: workflow-01-battle-system (move data for TurnAction), workflow-04-evolution (move preservation), workflow-05-breeding (egg move inheritance)

## Implementation Hints

- Models: `Move`, `SpeciesAbilityPool`, `SpeciesLearnset` in `src/modules/creature_species/models.py`
- Models: `CreatureMove`, `CreatureUnlockedMove` in `src/modules/player_creatures/models.py`
- Enums: `MoveCategory`, `MoveEffectType`, `LearnMethod` in `src/modules/creature_species/constants.py`
- Enum: `UnlockedMoveStatus` in `src/modules/player_creatures/constants.py`
- DTOs: Move, SpeciesAbilityPool, SpeciesLearnset DTOs in `src/modules/creature_species/dto.py`
- DTOs: CreatureMove, CreatureUnlockedMove DTOs in `src/modules/player_creatures/dto.py`
- Services: `MoveService`, `SpeciesAbilityPoolService`, `SpeciesLearnsetService` for reference data CRUD
- Services: `CreatureMoveService` for learn/forget/restore-pp/unlock operations
- Level-up unlock logic should be called from the level-up handler in `PlayerCreatureService`
- Composite index on `creature_unlocked_moves(creature_id, status)` is critical for available-moves queries
- `LearnMoveDTO` should reference `move_id` (not `ability_id`)
- Constants: `MAX_MOVE_SLOTS = 4`, `MAX_ABILITY_SLOTS = 3`
