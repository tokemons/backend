# Player Creatures

## Overview

Player-owned creature instances. Each creature has unique Individual Values (IVs), Effort Values (EVs), a nature, level, held item, ability, and shiny status. Players manage a party of up to 6 creatures and assign up to 4 moves per creature. Experience gain and leveling trigger stat recalculation. NFT linkage and breeding metadata are stored in separate one-to-one tables to isolate blockchain and breeding concerns from the core creature entity. Starter creatures are configurable via database rather than hardcoded.

## Domain Entities

### PlayerCreature
**Table**: `player_creatures`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique creature instance identifier |
| owner_character_id | UUID | FK(player_characters), indexed | Owning character |
| species_id | UUID | FK(creature_species), indexed | Species reference |
| nickname | String(50) | nullable | Player-assigned nickname |
| gender | String(20) | nullable | Creature gender |
| is_shiny | Boolean | default=False | Whether the creature is shiny |
| happiness | Integer | default=70 | Happiness value (0-255) |
| nature | String(20) | default="hardy" | Nature affecting stat modifiers |
| level | Integer | default=1 | Current level |
| experience | Integer | default=0 | Total accumulated experience |
| held_item_id | UUID | FK(held_item_templates), nullable | Currently held item |
| ability_id | UUID | FK(abilities), nullable | Creature's ability |
| iv_hp | Integer | default=0 | HP Individual Value (0-31) |
| iv_attack | Integer | default=0 | Attack Individual Value (0-31) |
| iv_defense | Integer | default=0 | Defense Individual Value (0-31) |
| iv_special_attack | Integer | default=0 | Special Attack Individual Value (0-31) |
| iv_special_defense | Integer | default=0 | Special Defense Individual Value (0-31) |
| iv_speed | Integer | default=0 | Speed Individual Value (0-31) |
| ev_hp | Integer | default=0 | HP Effort Value (0-252) |
| ev_attack | Integer | default=0 | Attack Effort Value (0-252) |
| ev_defense | Integer | default=0 | Defense Effort Value (0-252) |
| ev_special_attack | Integer | default=0 | Special Attack Effort Value (0-252) |
| ev_special_defense | Integer | default=0 | Special Defense Effort Value (0-252) |
| ev_speed | Integer | default=0 | Speed Effort Value (0-252) |
| current_hp | Integer | NOT NULL | Current hit points |
| max_hp | Integer | NOT NULL | Maximum hit points (computed) |
| attack | Integer | NOT NULL | Computed Attack stat |
| defense | Integer | NOT NULL | Computed Defense stat |
| special_attack | Integer | NOT NULL | Computed Special Attack stat |
| special_defense | Integer | NOT NULL | Computed Special Defense stat |
| speed | Integer | NOT NULL | Computed Speed stat |
| created_at | DateTime | NOT NULL | Record creation timestamp |
| updated_at | DateTime | NOT NULL | Last update timestamp |

### CreatureNFT
**Table**: `creature_nfts`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique NFT record identifier |
| creature_id | UUID | FK(player_creatures.id), UNIQUE, indexed | Linked creature (one-to-one) |
| nft_address | String(128) | NOT NULL | On-chain NFT address |
| nft_minted_at | DateTime | nullable | Timestamp of NFT minting |
| catch_tx_hash | String | nullable | On-chain catch transaction hash |
| caught_on_chain_at | DateTime | nullable | Timestamp of on-chain catch confirmation |
| catch_battle_id | UUID | nullable | Battle ID where creature was caught |
| created_at | DateTime | NOT NULL | Record creation timestamp |
| updated_at | DateTime | NOT NULL | Last update timestamp |

### CreatureBreedingInfo
**Table**: `creature_breeding_info`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique breeding info identifier |
| creature_id | UUID | FK(player_creatures.id), UNIQUE, indexed | Linked creature (one-to-one) |
| generation | Integer | default=0 | Breeding generation (wild-caught = 0) |
| breed_count | Integer | default=0 | Number of times this creature has bred |
| last_breed_time | DateTime | nullable | Timestamp of last breeding |
| parents_hash | String | nullable | Hash of parent creature IDs |
| pending_breed | Boolean | default=False | Whether currently in a breeding request |
| created_at | DateTime | NOT NULL | Record creation timestamp |
| updated_at | DateTime | NOT NULL | Last update timestamp |

### PartySlot
**Table**: `party_slots`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique slot identifier |
| character_id | UUID | FK(player_characters), indexed | Owning character |
| creature_id | UUID | FK(player_creatures), indexed | Creature in this slot |
| slot | Integer | CHECK(0-5) | Party position (0-5) |

**Unique constraints**: UNIQUE(character_id, slot), UNIQUE(character_id, creature_id)

### StarterSpecies
**Table**: `starter_species`

| Field | Type | Constraints | Description |
|-------|------|-------------|-------------|
| id | UUID | PK | Unique starter entry identifier |
| species_id | UUID | FK(creature_species.id), UNIQUE | Species available as starter |
| display_order | Integer | NOT NULL | Order in the selection UI |
| is_active | Boolean | default=True | Whether this starter is currently available |

## Business Rules

| ID | Rule |
|----|------|
| BR-PC-001 | IVs range from 0-31, set randomly at creation, never change afterward |
| BR-PC-002 | EVs max 252 per individual stat, max 510 total across all stats |
| BR-PC-003 | Shiny rate is 1/4096 (SHINY_RATE_BASE constant) |
| BR-PC-004 | Happiness range 0-255; default for wild-caught = 70, default for hatched = 120; evolution threshold = 220 |
| BR-PC-005 | Happiness changes: +5 on level up, +3 on heal, -5 on faint |
| BR-PC-006 | Party max size is 6 (MAX_PARTY_SIZE), slots numbered 0-5, no duplicate creatures in party |
| BR-PC-007 | Max 4 move slots per creature (MAX_MOVE_SLOTS) — see [core-09](core-09-creature-abilities.md) for full move management rules |
| BR-PC-008 | Starter selection: one per character, level 5, auto-assigned to slot 0, random IVs and nature, shiny roll applied; available starters configured via `starter_species` table |
| BR-PC-009 | EXP required to reach next level: level^2 x 100 |
| BR-PC-010 | Level up recalculates all computed stats using nature modifiers; HP gained from stat increase is added to current_hp |
| BR-PC-011 | Breeding: max 7 times per creature (MAX_BREED_COUNT); cooldowns vary by generation (gen 0: 5 min, gen 1-4: 1 hour, gen 5+: 24 hours) |
| BR-PC-012 | Stat formula: ((2 x base + IV + EV/4) x level / 100 + 5) x nature_modifier; HP uses separate formula without nature |

## User Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| US-PC-001 | As a player, I want to choose a starter creature so that I can begin my adventure | One-time selection from configured starters; creature created at level 5 with random IVs/nature; auto-added to party slot 0 |
| US-PC-002 | As a player, I want to view all my creatures so that I can manage my collection | Paginated list with full stats, IVs, EVs, nature, held item, and ability |
| US-PC-003 | As a player, I want to manage my party (add, remove, reorder) so that I have the right team for battles | Max 6 slots enforced; no duplicate creatures; reorder via PUT with full slot array |
| US-PC-004 | As a player, I want to nickname my creatures so that I can personalize them | Ownership validated; nickname updated on PATCH |
| US-PC-005 | As a player, I want to see evolution options for my creature so that I know when it can evolve | Eligibility checked against level, happiness, held item, time of day, and trade requirements |
| US-PC-006 | As a player, I want to evolve my creature so that it becomes stronger | Species changed; all stats recalculated for new species base stats; moves and ability may change |
| US-PC-007 | As a player, I want to manage my creature's moves so that I can optimize my battle strategy | Learn new moves from unlocked pool (max 4 slots); forget moves to make room; restore PP at healing centers — see [core-09](core-09-creature-abilities.md) for detailed rules |
| US-PC-008 | As an admin, I want to grant creatures to players so that I can support events and testing | Full control over all stats, IVs, EVs, level, shiny status, and ability |

## API Endpoints

| Method | Path | Auth | Description | Request | Response |
|--------|------|------|-------------|---------|----------|
| GET | `/v1/player-creatures/mine` | Required | List all creatures owned by current player | limit, offset query params | PaginatedResponse[PlayerCreatureReadDTO] |
| GET | `/v1/player-creatures/{id}` | Required | Get a specific creature by ID | - | PlayerCreatureReadDTO |
| PATCH | `/v1/player-creatures/{id}` | Required | Update creature (nickname, held item) | PlayerCreatureUpdateDTO | PlayerCreatureReadDTO |
| POST | `/v1/player-creatures/grant` | Admin | Grant a creature to a player | PlayerCreatureGrantDTO | PlayerCreatureReadDTO (201) |
| GET | `/v1/player-creatures/starters` | Required | Get available starter creature info | - | list[StarterInfoDTO] |
| POST | `/v1/player-creatures/choose-starter` | Required | Choose a starter creature | StarterChoiceDTO | PlayerCreatureReadDTO (201) |
| GET | `/v1/player-creatures/party` | Required | Get current party | - | list[PartySlotReadDTO] |
| PUT | `/v1/player-creatures/party` | Required | Reorder entire party | list[PartySlotUpdateDTO] | list[PartySlotReadDTO] |
| POST | `/v1/player-creatures/party/add` | Required | Add a creature to the party | PartyAddDTO | PartySlotReadDTO (201) |
| DELETE | `/v1/player-creatures/party/{slot}` | Required | Remove creature from party slot | - | 204 No Content |
| GET | `/v1/player-creatures/{id}/moves` | Required | Get creature's equipped moves | - | list[CreatureMoveReadDTO] |
| GET | `/v1/player-creatures/{id}/moves/available` | Required | Get unlocked moves available to learn | - | list[CreatureUnlockedMoveReadDTO] |
| POST | `/v1/player-creatures/{id}/moves/learn` | Required | Learn a move from unlocked pool | LearnMoveDTO (move_id, slot) | CreatureMoveReadDTO (201) |
| DELETE | `/v1/player-creatures/{id}/moves/{slot}` | Required | Forget a move (no unlock restore) | - | 204 No Content |
| POST | `/v1/player-creatures/{id}/moves/restore-pp` | Required | Restore PP for all moves | - | list[CreatureMoveReadDTO] |

> Move management endpoints are fully specified in [core-09-creature-abilities.md](core-09-creature-abilities.md).
| GET | `/v1/player-creatures/{id}/evolution-options` | Required | Get available evolution paths | - | list[EvolutionOptionDTO] |
| POST | `/v1/player-creatures/{id}/evolve` | Required | Evolve the creature | EvolveRequestDTO | PlayerCreatureReadDTO |

## Dependencies

- Depends on: core-01-authentication, core-02-characters, core-03-creature-species, core-09-creature-abilities
- Required by: workflow-01-battle-system, workflow-02-wild-encounters, workflow-04-evolution, workflow-05-breeding

## Implementation Hints

- Services: `PlayerCreatureService`, `PartyService`, `CreatureMoveService`
- IV generation: `roll_all_ivs()` produces random values 0-31 for each stat
- EV management: `add_evs()` respects both per-stat (252) and total (510) limits
- Stat recalculation triggered on: level up, evolution, EV change, held item change (if stat-affecting)
- NFT fields extracted to `CreatureNFT` table (one-to-one); managed by blockchain services
- Breeding metadata extracted to `CreatureBreedingInfo` table (one-to-one); managed by breeding services
- Starter species configured via `starter_species` table; admin can add/remove starters without code changes
