# Database Architecture

PostgreSQL 15+ is the primary data store. ~35 tables organized in 4 dependency tiers.

## ER Diagram

```mermaid
erDiagram
    %% Tier 0 — Foundational
    users ||--o{ user_roles : has
    roles ||--o{ user_roles : assigned_to
    roles ||--o{ role_permissions : has
    permissions ||--o{ role_permissions : granted_by

    creature_species ||--o{ abilities : has
    maps ||--o{ map_portals : contains
    item_templates {
        uuid id PK
        string slug UK
    }

    %% Tier 1 — Character Layer
    users ||--|| player_characters : owns
    player_characters ||--|| rebate_accounts : has
    player_characters ||--o{ currency_accounts : has
    currency_accounts ||--o{ currency_transactions : logs
    maps ||--o{ npcs : placed_on
    npcs ||--o{ dialogue_nodes : has
    dialogue_nodes ||--o{ dialogue_choices : has

    %% Tier 2 — Game Objects
    player_characters ||--o{ player_creatures : owns
    creature_species ||--o{ player_creatures : species_of
    player_creatures ||--o| creature_nfts : minted_as
    player_creatures ||--o| creature_breeding_info : breeding_data
    player_characters ||--o{ party_slots : has
    party_slots }o--|| player_creatures : contains
    player_characters ||--o{ player_inventory : has
    player_inventory }o--|| item_templates : references
    maps ||--o{ wild_spawn_zones : defines
    wild_spawn_zones ||--o{ wild_spawn_species : spawns

    %% Tier 3 — Workflows
    player_characters ||--o{ battles : participates
    battles ||--o{ battle_turns : has
    creature_species ||--o{ evolution_triggers : from_to
    player_characters ||--o{ eggs : owns
    player_characters ||--o{ breeding_requests : requests
    npcs ||--o{ quest_templates : gives
    quest_templates ||--o{ quest_steps : has
    quest_templates ||--o{ quest_rewards : grants
    player_characters ||--o{ player_quests : tracks
    player_quests ||--o{ player_quest_steps : tracks
    player_characters ||--o{ trades : participates
    trades ||--o{ trade_items : contains
    player_characters ||--o{ auction_listings : creates
    auction_listings ||--o{ auction_bids : receives
    tournaments ||--o{ tournament_registrations : has
    tournaments ||--o{ tournament_rounds : has
    tournament_rounds ||--o{ tournament_matches : has
```

## Table Organization by Tier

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
maps ──── player_characters (current_map_id)
maps ──< npcs ──< dialogue_nodes ──< dialogue_choices
```

### Tier 2 — Game Objects

```
player_characters ──< player_creatures ──── creature_nfts (1:1)
                           │              └── creature_breeding_info (1:1)
creature_species ──── player_creatures (species_id)
player_characters ──< party_slots >── player_creatures
player_characters ──< player_inventory >── item_templates
maps ──< wild_spawn_zones ──< wild_spawn_species >── creature_species
```

### Tier 3 — Workflows

```
player_characters ──< battles ──< battle_turns
creature_species ──< evolution_triggers (from/to species)
player_characters ──< eggs, breeding_requests
npcs ──< quest_templates ──< quest_steps, quest_rewards
player_characters ──< player_quests ──< player_quest_steps
player_characters ──< trades ──< trade_items
player_characters ──< auction_listings ──< auction_bids
tournaments ──< tournament_registrations, tournament_rounds ──< tournament_matches
```

## Naming Conventions

PostgreSQL naming conventions are enforced via SQLAlchemy `MetaData`:

```python
POSTGRES_NAMING_CONVENTION = {
    "ix": "%(table_name)s_%(column_0_N_name)s_idx",
    "uq": "%(table_name)s_%(column_0_N_name)s_key",
    "ck": "%(table_name)s_%(constraint_name)s_check",
    "fk": "%(table_name)s_%(column_0_name)s_fkey",
    "pk": "%(table_name)s_pkey",
}
```

| Convention | Example |
|-----------|---------|
| Table names | `snake_case`, plural (`player_creatures`) |
| Column names | `snake_case` (`owner_character_id`) |
| PK constraint | `player_creatures_pkey` |
| FK constraint | `player_creatures_species_id_fkey` |
| Unique constraint | `users_public_key_key` |
| Index | `player_creatures_owner_character_id_idx` |
| Check constraint | `currency_accounts_balance_check` |

All `datetime` columns are timezone-aware (`DateTime(timezone=True)`).
All UUID primary keys default to `uuid.uuid4`.

## Cascade Strategy

Each FK relationship has a specific cascade behavior with documented rationale.

### CASCADE (parent deletion removes children)

| Parent | Child | Rationale |
|--------|-------|-----------|
| `users` | `user_roles` | Role assignments meaningless without user |
| `roles` | `role_permissions` | Permission mappings belong to role |
| `maps` | `map_portals` | Portals belong to map |
| `npcs` | `dialogue_nodes` | Dialogue belongs to NPC |
| `dialogue_nodes` | `dialogue_choices` | Choices belong to node |
| `player_characters` | `currency_accounts` | Character's economy state |
| `player_characters` | `player_inventory` | Character's items |
| `player_characters` | `party_slots` | Character's party |
| `player_characters` | `player_quests` | Character's quest progress |
| `player_quests` | `player_quest_steps` | Progress belongs to quest instance |
| `quest_templates` | `quest_steps` | Steps define the quest |
| `quest_templates` | `quest_rewards` | Rewards define the quest |
| `shops` | `shop_items` | Shop inventory belongs to shop |
| `trades` | `trade_items` | Items belong to trade session |
| `tournaments` | `tournament_registrations` | Registrations belong to tournament |
| `tournaments` | `tournament_rounds` | Rounds belong to tournament |
| `tournament_rounds` | `tournament_matches` | Matches belong to round |
| `auction_listings` | `auction_bids` | Bids belong to listing |
| `wild_spawn_zones` | `wild_spawn_species` | Species config belongs to zone |

### RESTRICT (prevent parent deletion)

| Parent | Child | Rationale |
|--------|-------|-----------|
| `creature_species` | `eggs` | Cannot delete species with existing eggs |
| `creature_species` | `player_creatures` | Cannot delete species with existing creatures |

### SET NULL (clear reference on parent deletion)

| Parent | Child (FK column) | Rationale |
|--------|-------------------|-----------|
| `player_creatures` | `eggs.mother_id`, `eggs.father_id` | Preserve egg even if parent creature deleted |
| `player_creatures` | `eggs.hatched_creature_id` | Preserve egg record if hatched creature deleted |
| `player_creatures` | `breeding_requests.child_creature_id` | Preserve request history |
| `npcs` | `quest_templates.quest_giver_npc_id` | Quest survives NPC removal |
| `item_templates` | `quest_rewards.item_template_id` | Reward record survives item deletion |
| `creature_species` | `quest_rewards.creature_species_id` | Reward record survives species deletion |
| `maps` | `shops.map_id` | Shop survives map deletion |
| `battles` | `tournament_matches.battle_id` | Match record survives battle deletion |
| `tournament_matches` | `tournament_matches.next_match_id` | Self-ref survives match deletion |
| `player_characters` | `auction_listings.winner_character_id` | Listing survives winner deletion |

## Index Strategy

### Primary Indexes

Every table has a PK index on `id` (UUID), auto-created.

### Unique Indexes

| Table | Columns | Purpose |
|-------|---------|---------|
| `users` | `public_key` | TON wallet lookup |
| `users` | `telegram_id` | Telegram auth lookup |
| `player_characters` | `user_id` | One character per user |
| `creature_species` | `slug` | Species lookup by slug |
| `creature_species` | `tokedex_number` | Tokedex number lookup |
| `abilities` | `slug` | Ability lookup by slug |
| `maps` | `slug` | Map lookup by slug |
| `npcs` | `slug` | NPC lookup by slug |
| `item_templates` | `slug` | Item lookup by slug |
| `shops` | `slug` | Shop lookup by slug |
| `currency_accounts` | `(owner_character_id, currency_code)` | One account per currency |
| `party_slots` | `(character_id, slot)` | One creature per slot |
| `party_slots` | `(character_id, creature_id)` | No duplicate creatures in party |
| `player_inventory` | `(character_id, item_template_id)` | One row per item type |
| `shop_items` | `(shop_id, item_template_id)` | No duplicate shop items |
| `wild_spawn_species` | `(spawn_zone_id, species_id)` | One species per zone entry |
| `evolution_triggers` | `(from_species_id, to_species_id)` | One trigger per species pair |
| `dialogue_nodes` | `(npc_id, node_key)` | Unique node keys per NPC |
| `player_quest_steps` | `(player_quest_id, quest_step_id)` | One progress per step |
| `tournament_registrations` | `(tournament_id, character_id)` | One registration per player |
| `tournament_rounds` | `(tournament_id, round_number)` | One round per number |

### Composite Indexes (performance)

| Table | Columns | Query Pattern |
|-------|---------|---------------|
| `map_portals` | `(from_map_id, from_x, from_y)` | Portal lookup by position |
| `npcs` | `(map_id, x, y)` | NPC spatial lookup |
| `wild_spawn_zones` | `(map_id, x, y)` | Spawn zone spatial lookup |
| `quest_steps` | `(quest_id, step_order)` | Ordered step retrieval |
| `player_quests` | `(character_id, quest_id)` | Player's quest lookup |
| `player_quests` | `(character_id, status)` | Active quests filter |
| `eggs` | `(owner_character_id, hatched_at)` | Unhatched eggs filter |
| `auction_listings` | `(status, end_time)` | Settlement batch query |
| `tournaments` | `(registration_start, registration_end)` | Registration window |
| `tournament_matches` | `(player_1_id, player_2_id)` | Player's matches |

### FK Indexes (single-column)

All FK columns have indexes for JOIN performance. Key ones:

- `player_creatures.owner_character_id`
- `player_creatures.species_id`
- `battles.initiator_character_id`
- `auction_listings.seller_character_id`
- `tournament_registrations.character_id`
- `breeding_requests.status`
- `tournaments.status`
- `quest_templates.quest_giver_npc_id`

## JSONB Usage

JSONB is used for semi-structured data that is read as a blob and never used in WHERE/JOIN clauses. See [ADR-006](adr/006-jsonb-vs-normalized.md) for the decision criteria and [ADR-014](adr/014-jsonb-condition-semantics.md) for condition evaluation semantics.

### Decision Matrix

| Criteria | Use JSONB | Use Normalized Table |
|----------|-----------|---------------------|
| Read as a blob | Yes | — |
| Variable schema | Yes | — |
| Never in WHERE/JOIN | Yes | — |
| Needs WHERE clause | — | Yes |
| Needs UNIQUE constraint | — | Yes |
| Needs FK reference | — | Yes |
| Frequent partial updates | — | Yes |

### JSONB Field Catalog

| Table | Column | Content Example | Access Pattern |
|-------|--------|----------------|----------------|
| `users` | `wallet_addresses` | `["EQ...abc"]` | Read on auth, append on new wallet |
| `creature_species` | `egg_groups` | `["monster", "field"]` | Read for breeding compatibility |
| `abilities` | `effect_metadata` | `{"type": "fire", "threshold": 0.33}` | Read in battle calculations |
| `maps` | `collision_data` | `[[0,1,0],[1,0,1]]` | Bulk read for pathfinding |
| `maps` | `access_conditions` | `{"min_level": 30}` | Read on map entry |
| `map_portals` | `conditions` | `{"min_level": 10}` | Read on portal traverse |
| `dialogue_nodes` | `condition` | `{"quest_id": "..."}` | Read on NPC interaction |
| `dialogue_choices` | `action` | `{"type": "start_quest"}` | Read on choice selection |
| `quest_templates` | `prerequisites` | `{"required_quests": [...]}` | Read on quest accept |
| `quest_steps` | `trigger_conditions` | `{"species_id": "..."}` | Read on event trigger |
| `battle_turns` | `events` | `[{"type": "damage", "amount": 45}]` | Write-once, read for replay |
| `eggs` | `inherited_moves` | `["tackle", "ember"]` | Read once at hatch |
| `tournaments` | `prizes` | `{"1": 1000, "2": 500}` | Read on tournament end |
| `item_templates` | `item_metadata` | `{"evolution_stone": "fire"}` | Read on item use |
| `wild_spawn_species` | `spawn_time_periods` | `["night", "dusk"]` | Read for spawn filtering |

## Migration Strategy

### Order

Alembic migrations must follow dependency order (FK targets before FK sources):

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

### Naming Convention

```
uv run alembic revision --autogenerate -m "add_<module>_tables"
uv run alembic revision --autogenerate -m "add_<column>_to_<table>"
uv run alembic revision --autogenerate -m "create_<index>_on_<table>"
```

### Rollback Policy

- Every migration must have a working `downgrade()` function
- Test downgrade in CI before applying to production
- For data migrations, `downgrade()` may be a no-op with a comment explaining why

## Connection Pool

| Setting | Value | Rationale |
|---------|-------|-----------|
| `pool_size` | 8 | Matches typical web worker count |
| `max_overflow` | 4 | Handles traffic spikes (up to 12 total connections) |
| `pool_timeout` | 10s | Fail fast if pool is exhausted |
| `pool_recycle` | 300s | Prevent stale connections from PG `idle_in_transaction_session_timeout` |
| `pool_pre_ping` | True | Verify connection health before checkout |

See [ADR-017](adr/017-lazy-engine-initialization.md) for engine initialization strategy.
