# Database Architecture

## ER-Map Overview

~35 tables organized in 4 tiers by dependency order.

### Tier 0 — Foundational

```
users ──< user_roles >── roles ──< role_permissions >── permissions
creature_species ──< abilities
maps ──< map_portals (self-referencing: from_map_id, to_map_id)
item_templates
```

### Tier 1 — Character Layer

```
users ──── player_characters ──── rebate_accounts (1:1)
                │
                ├──< currency_accounts ──< currency_transactions
                │
maps ──── player_characters (current_map_id)

maps ──< npcs ──< dialogue_nodes ──< dialogue_choices
              │
              └── shops (shop_id FK, nullable)
```

### Tier 2 — Game Objects

```
player_characters ──< player_creatures ──── creature_nfts (1:1)
                           │              └── creature_breeding_info (1:1)
                           │
creature_species ──── player_creatures (species_id)
abilities ──── player_creatures (ability_id)
item_templates ──── player_creatures (held_item_id)

player_characters ──< party_slots >── player_creatures

player_characters ──< player_inventory >── item_templates

creature_species ──< starter_species

maps ──< wild_spawn_zones ──< wild_spawn_species >── creature_species
wild_creature_instances
```

### Tier 3 — Workflows

```
# Battles
player_characters ──< battles (initiator/opponent)
player_creatures ──── battles (initiator/opponent creature)
battles ──< battle_turns

# Evolution
creature_species ──< evolution_triggers (from/to species)

# Breeding
player_characters ──< eggs
player_creatures ──── eggs (mother_id, father_id)
player_characters ──< breeding_requests

# Quests
npcs ──< quest_templates (quest_giver/turn_in NPC)
quest_templates ──< quest_steps
quest_templates ──< quest_rewards
player_characters ──< player_quests ──< player_quest_steps >── quest_steps

# Economy
shops ──< shop_items >── item_templates
player_characters ──< trades ──< trade_items
player_characters ──< auction_listings ──< auction_bids

# Tournaments
player_characters ──< tournaments (created_by)
tournaments ──< tournament_registrations >── player_characters
tournaments ──< tournament_rounds ──< tournament_matches
tournament_matches (self-referencing: next_match_id)
```

## Cascade Strategy

Each FK relationship has a specific cascade behavior:

### CASCADE (parent deletion removes children)

| Parent | Child | Rationale |
|--------|-------|-----------|
| users | user_roles | Role assignments are meaningless without user |
| roles | role_permissions | Permission mappings belong to role |
| maps | map_portals | Portals belong to map |
| npcs | dialogue_nodes | Dialogue belongs to NPC |
| dialogue_nodes | dialogue_choices | Choices belong to node |
| player_characters | currency_accounts | Character's economy state |
| player_characters | player_inventory | Character's items |
| player_characters | party_slots | Character's party |
| player_characters | player_quests | Character's quest progress |
| player_quests | player_quest_steps | Progress belongs to quest instance |
| quest_templates | quest_steps | Steps define the quest |
| quest_templates | quest_rewards | Rewards define the quest |
| shops | shop_items | Shop inventory belongs to shop |
| trades | trade_items | Items belong to trade session |
| tournaments | tournament_registrations | Registrations belong to tournament |
| tournaments | tournament_rounds | Rounds belong to tournament |
| tournament_rounds | tournament_matches | Matches belong to round |
| auction_listings | auction_bids | Bids belong to listing |
| wild_spawn_zones | wild_spawn_species | Species config belongs to zone |

### RESTRICT (prevent parent deletion)

| Parent | Child | Rationale |
|--------|-------|-----------|
| creature_species | eggs (species_id) | Cannot delete species with existing eggs |
| creature_species | player_creatures (species_id) | Cannot delete species with existing creatures |

### SET NULL (clear reference on parent deletion)

| Parent | Child | Rationale |
|--------|-------|-----------|
| player_creatures | eggs (mother_id, father_id) | Preserve egg even if parent creature deleted |
| player_creatures | eggs (hatched_creature_id) | Preserve egg record if hatched creature deleted |
| player_creatures | breeding_requests (child_creature_id) | Preserve request history |
| npcs | quest_templates (quest_giver_npc_id, turn_in_npc_id) | Quest survives NPC removal |
| item_templates | quest_rewards (item_template_id) | Reward record survives item deletion |
| creature_species | quest_rewards (creature_species_id) | Reward record survives species deletion |
| maps | shops (map_id) | Shop survives map deletion |
| battles | tournament_matches (battle_id) | Match record survives battle deletion |
| tournament_matches | tournament_matches (next_match_id) | Self-ref survives match deletion |
| player_characters | auction_listings (winner_character_id) | Listing survives winner deletion |

## Index Strategy

### Primary Indexes (auto-created)

Every table has a PK index on `id` (UUID).

### Unique Indexes

| Table | Columns | Purpose |
|-------|---------|---------|
| users | public_key | TON wallet lookup |
| users | telegram_id | Telegram auth lookup |
| player_characters | user_id | One character per user |
| creature_species | slug | Species lookup by slug |
| creature_species | pokedex_number | Pokedex number lookup |
| abilities | slug | Ability lookup by slug |
| maps | slug | Map lookup by slug |
| npcs | slug | NPC lookup by slug |
| item_templates | slug | Item lookup by slug |
| shops | slug | Shop lookup by slug |
| currency_accounts | (owner_character_id, currency_code) | One account per currency |
| party_slots | (character_id, slot) | One creature per slot |
| party_slots | (character_id, creature_id) | No duplicate creatures |
| player_inventory | (character_id, item_template_id) | One row per item type |
| shop_items | (shop_id, item_template_id) | No duplicate shop items |
| wild_spawn_species | (spawn_zone_id, species_id) | One species per zone entry |
| evolution_triggers | (from_species_id, to_species_id) | One trigger per species pair |
| dialogue_nodes | (npc_id, node_key) | Unique node keys per NPC |
| player_quest_steps | (player_quest_id, quest_step_id) | One progress per step |
| tournament_registrations | (tournament_id, character_id) | One registration per player |
| tournament_rounds | (tournament_id, round_number) | One round per number |

### Composite Indexes (performance)

| Table | Columns | Query Pattern |
|-------|---------|---------------|
| map_portals | (from_map_id, from_x, from_y) | Portal lookup by position |
| npcs | (map_id, x, y) | NPC spatial lookup |
| wild_spawn_zones | (map_id, x, y) | Spawn zone spatial lookup |
| quest_steps | (quest_id, step_order) | Ordered step retrieval |
| player_quests | (character_id, quest_id) | Player's quest lookup |
| player_quests | (character_id, status) | Active quests filter |
| eggs | (owner_character_id, hatched_at) | Unhatched eggs filter |
| auction_listings | (status, end_time) | Settlement batch query |
| tournaments | (registration_start, registration_end) | Registration window lookup |
| tournament_matches | (player_1_id, player_2_id) | Player's matches lookup |

### Single-Column Indexes (FK lookups)

All FK columns should have indexes for JOIN performance. Key ones:

- `player_creatures.owner_character_id`
- `player_creatures.species_id`
- `battles.initiator_character_id`
- `auction_listings.seller_character_id`
- `tournament_registrations.character_id`
- `breeding_requests.status`
- `tournaments.status`
- `quest_templates.quest_giver_npc_id`

## JSONB Usage

JSONB is used for semi-structured data that is **not used in WHERE clauses or JOINs** in regular queries.

| Table | Column | Content | Why JSONB |
|-------|--------|---------|-----------|
| users | wallet_addresses | `["EQ...abc", "EQ...def"]` | Variable-length list, rarely queried |
| creature_species | egg_groups | `["monster", "field"]` | Small list, read-only reference |
| abilities | effect_metadata | `{"type": "fire", "threshold": 0.33}` | Variable schema per ability type |
| maps | collision_data | `[[0,1,0],[1,0,1]]` | Large 2D array, bulk read/write only |
| maps | access_conditions | `{"min_level": 30, "required_badges": [...]}` | Optional, variable schema |
| map_portals | conditions | `{"min_level": 10, "required_item": "..."}` | Optional portal conditions |
| dialogue_nodes | condition | `{"quest_id": "...", "quest_status": "..."}` | Flexible condition matching |
| dialogue_choices | action | `{"type": "start_quest", "quest_id": "..."}` | Variable action schema |
| quest_templates | prerequisites | `{"required_quests": [...], "min_level": 5}` | Complex prerequisite rules |
| quest_templates | branch_info | `{"branch_id": "path_a", "parent_quest_slug": "main"}` | Optional branching metadata |
| quest_templates | auto_start_trigger | `{"event_type": "zone_enter", "map_id": "..."}` | Optional trigger config |
| quest_steps | trigger_conditions | `{"species_id": "...", "map_id": "..."}` | Flexible condition matching |
| battle_turns | events | `[{"type": "damage", "amount": 45}, ...]` | Turn event log, write-once |
| eggs | inherited_moves | `["tackle", "ember"]` | Small list, read at hatch |
| tournaments | prizes | `{"1": 1000, "2": 500, "3": 250}` | Flexible prize config |
| item_templates | item_metadata | `{"evolution_stone": "fire"}` | Optional per-item-type metadata |
| wild_spawn_species | spawn_time_periods | `["night", "dusk"]` | Small filter list |

### JSONB Principle

> If a field would require a WHERE clause or JOIN in a frequent query, normalize it into a separate table. JSONB is for data that is read as a blob, written infrequently, and never used as a join key.

## Naming Conventions

PostgreSQL naming conventions are enforced via SQLAlchemy MetaData:

```python
POSTGRES_NAMING_CONVENTION = {
    "ix": "%(table_name)s_%(column_0_N_name)s_idx",
    "uq": "%(table_name)s_%(column_0_N_name)s_key",
    "ck": "%(table_name)s_%(constraint_name)s_check",
    "fk": "%(table_name)s_%(column_0_name)s_fkey",
    "pk": "%(table_name)s_pkey",
}
```

All `datetime` columns are timezone-aware (`DateTime(timezone=True)`).
All UUID columns default to `uuid.uuid4`.

## Migration Order

Alembic migrations must be created in dependency order:

1. `users`, `roles`, `permissions`, `role_permissions`, `user_roles`
2. `creature_species`, `abilities`
3. `maps`, `map_portals`
4. `item_templates`
5. `player_characters`, `rebate_accounts`
6. `currency_accounts`, `currency_transactions`
7. `shops`, `shop_items`
8. `npcs`, `dialogue_nodes`, `dialogue_choices`
9. `player_creatures`, `creature_nfts`, `creature_breeding_info`
10. `party_slots`, `starter_species`
11. `player_inventory`
12. `wild_spawn_zones`, `wild_spawn_species`, `wild_creature_instances`
13. `evolution_triggers`
14. `battles`, `battle_turns`
15. `eggs`, `breeding_requests`
16. `quest_templates`, `quest_steps`, `quest_rewards`, `player_quests`, `player_quest_steps`
17. `trades`, `trade_items`
18. `auction_listings`, `auction_bids`
19. `tournaments`, `tournament_registrations`, `tournament_rounds`, `tournament_matches`
