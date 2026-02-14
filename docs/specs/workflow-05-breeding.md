# Breeding System

## Overview

Off-chain and on-chain creature breeding. Two compatible parents produce an Egg that hatches after walking steps. Egg groups determine compatibility (Ditto breeds with anything except Undiscovered). On-chain breeding via smart contract with fees and cooldowns. Hatched creatures inherit egg moves from parents and are added to party if space is available.

## Domain Entities

### Egg

**Table**: `eggs`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| owner_character_id | UUID | FK(player_characters.id) ON DELETE CASCADE, indexed |
| mother_id | UUID | FK(player_creatures.id) ON DELETE SET NULL, nullable |
| father_id | UUID | FK(player_creatures.id) ON DELETE SET NULL, nullable |
| species_id | UUID | FK(creature_species.id) ON DELETE RESTRICT, indexed |
| current_steps | Integer | default=0 |
| required_steps | Integer | NOT NULL |
| inherited_moves | JSONB | default=[] (list of move slugs) |
| created_at | DateTime | default=now |
| hatched_at | DateTime | nullable |
| hatched_creature_id | UUID | FK(player_creatures.id) ON DELETE SET NULL, nullable |

**Indexes**:
- `ix_eggs_owner_hatched` on (owner_character_id, hatched_at)

### BreedingRequest

**Table**: `breeding_requests`

| Column | Type | Constraints |
|--------|------|-------------|
| id | UUID | PK, default uuid4 |
| character_id | UUID | FK(player_characters.id) ON DELETE CASCADE, indexed |
| sire_creature_id | UUID | FK(player_creatures.id) ON DELETE SET NULL, nullable, indexed |
| dam_creature_id | UUID | FK(player_creatures.id) ON DELETE SET NULL, nullable, indexed |
| breed_id | String(66) | UNIQUE, nullable, indexed |
| tx_hash | String(66) | nullable |
| status | BreedingRequestStatus | default=PENDING, indexed |
| fee_paid | BigInteger | NOT NULL (nanoTON) |
| child_creature_id | UUID | FK(player_creatures.id) ON DELETE SET NULL, nullable |
| error_message | Text | nullable |
| created_at | DateTime | default=now |
| completed_at | DateTime | nullable |

### BreedingRequestStatus enum

`pending`, `executing`, `completed`, `failed`, `cancelled`

### EggGroup enum (15 values)

`monster`, `water1`, `water2`, `water3`, `bug`, `flying`, `field`, `fairy`, `grass`, `human_like`, `mineral`, `amorphous`, `ditto`, `dragon`, `undiscovered`

### Gender enum

`male`, `female`, `genderless`

## Business Rules

| ID | Rule |
|----|------|
| BR-BRD-001 | Cannot breed a creature with itself (creature1.id == creature2.id) |
| BR-BRD-002 | Creatures in the "undiscovered" egg group or with empty egg_groups cannot breed |
| BR-BRD-003 | Two Ditto cannot breed together |
| BR-BRD-004 | Non-Ditto breeding requires one male and one female parent |
| BR-BRD-005 | Creatures must share at least one egg group (Ditto bypasses this check) |
| BR-BRD-006 | Max breed count per creature: 7 (MAX_BREED_COUNT) |
| BR-BRD-007 | Cooldowns by generation: Gen 0 = 300s (5min), Gen 1-4 = 3600s (1hr), Gen 5+ = 86400s (24hr) |
| BR-BRD-008 | Cannot breed if creature has pending_breed flag set (locked for on-chain breeding) |
| BR-BRD-009 | Offspring species determined from non-Ditto parent; if both non-Ditto, from female parent |
| BR-BRD-010 | Hatched creatures start at level 1 with happiness = 120 (HAPPINESS_DEFAULT_EGG) |
| BR-BRD-011 | Generation = max(parent_generations) + 1, default 1 if no parents found |
| BR-BRD-012 | On-chain fee: BASE_BREEDING_FEE_NANOTON (0.5 TON) * 2^max(sire_breed_count, dam_breed_count) |
| BR-BRD-013 | Off-chain tokeCOIN cost: BREEDING_BASE (100) * 2^(rarity_sum - 2) |
| BR-BRD-014 | Inherited egg moves: intersection of offspring species EGG learnset and moves known by either parent |
| BR-BRD-015 | Auto-adds hatched creature to party if next_slot < MAX_PARTY_SIZE (6) |
| BR-BRD-016 | Gender determined by species gender_ratio: -1 = genderless, otherwise random percent comparison |
| BR-BRD-017 | Shiny chance rolled at hatch via roll_shiny() (1/4096 base rate) |
| BR-BRD-018 | IVs randomly rolled at hatch, nature randomly assigned |
| BR-BRD-019 | Steps capped at required_steps (cannot exceed) |
| BR-BRD-020 | Cannot add steps to or hatch an already-hatched egg |

## User Stories

| ID | Story | Notes |
|----|-------|-------|
| US-BRD-001 | As a player, I want to check breeding compatibility of two creatures | Returns compatible flag, reason, expected offspring species, inheritable moves, estimated steps |
| US-BRD-002 | As a player, I want to breed two creatures to create an egg | Both creatures must be owned by the player and compatible |
| US-BRD-003 | As a player, I want to walk to accumulate steps on my eggs | Steps capped at required amount |
| US-BRD-004 | As a player, I want to hatch eggs when they reach required steps | Creates new creature at level 1, auto-adds to party if space |
| US-BRD-005 | As a player, I want to initiate on-chain breeding for NFT creatures | Locks parent creatures, calculates fee, creates BreedingRequest |
| US-BRD-006 | As a player, I want to confirm or cancel on-chain breeding requests | Confirm links child creature, cancel unlocks parents |
| US-BRD-007 | As a player, I want to see breeding fee estimates by breed count | Fee table with nanoTON and TON values |
| US-BRD-008 | As a player, I want to view my eggs and their hatching progress | Paginated list with progress percentage |
| US-BRD-009 | As a player, I want to view my on-chain breeding requests | Filterable by status |

## API Endpoints

| Method | Path | Auth | Description | Response |
|--------|------|------|-------------|----------|
| GET | `/v1/breeding/compatibility` | Required | Check breeding compatibility (query: parent1_id, parent2_id) | CompatibilityResultDTO |
| POST | `/v1/breeding/breed` | Required | Create egg from two parents | EggStatusDTO (201) |
| GET | `/v1/breeding/eggs` | Required | List unhatched eggs (paginated) | PaginatedResponse[EggStatusDTO] |
| GET | `/v1/breeding/eggs/{egg_id}` | Required | Get single egg status | EggStatusDTO |
| POST | `/v1/breeding/eggs/{egg_id}/steps` | Required | Add steps to egg (query: steps, 1-10000) | EggStatusDTO |
| POST | `/v1/breeding/eggs/{egg_id}/hatch` | Required | Hatch a ready egg | HatchResultDTO (201) |
| POST | `/v1/breeding/breed/on-chain` | Required | Create on-chain breeding request | BreedingRequestDTO (201) |
| POST | `/v1/breeding/breed/confirm` | Required | Confirm successful on-chain breeding | BreedingRequestDTO |
| POST | `/v1/breeding/breed/cancel` | Required | Cancel pending breeding request | BreedingRequestDTO |
| GET | `/v1/breeding/breed/fee-table` | None | Get breeding fee table by breed count | BreedingFeeTableDTO |
| GET | `/v1/breeding/breed/requests` | Required | Get breeding requests (query: status_filter) | list[BreedingRequestDTO] |

## Dependencies

- **Depends on**: `core-03-creature-species`, `core-04-player-creatures`, `core-07-currency`
- **Integration**: Blockchain breeding contract service for on-chain breeding
- **Integration**: Moves module for egg move learnsets (LearnMethod.EGG)

## Implementation Hints

- **Services**: `BreedingService` (compatibility + egg creation), `EggService` (listing, walking, hatching), `BreedingContractService` (on-chain)
- **Compatibility logic** uses protocol types `HasEggGroups` and `HasGender` for loose coupling
- **Egg moves** determined by querying `SpeciesLearnset` for offspring species where `learn_method == LearnMethod.EGG`, then intersecting with moves known by both parents via `CreatureMove`
- **Stat calculation** at hatch uses `calculate_max_hp()` and `calculate_stat()` from creature stat utilities
- **Move initialization** at hatch calls `CreatureMoveService.initialize_moves_with_egg_moves()` to set up level-1 moves plus inherited egg moves
- **On-chain fee formula**: `BASE_BREEDING_FEE_NANOTON * 2^max(sire_breed_count, dam_breed_count)`, where BASE = 500,000,000 nanoTON (0.5 TON)
- **Off-chain cost formula**: `100 * 2^(rarity_sum - 2)` tokeCOIN, where rarity_sum = sum of parent rarities (2-10)
