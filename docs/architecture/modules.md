# Module Architecture

## Dependency Graph

Dependencies flow strictly downward through tiers. No upward or circular dependencies.

```
Tier 0 (Foundational)         Tier 1 (Character)          Tier 2 (Game Objects)       Tier 3 (Workflows)
─────────────────────         ──────────────────          ─────────────────────       ──────────────────

auth ─────────────────> characters ──────────────> player_creatures ──────> battles
                              │                        │      │               │
creature_species ─────────────┼────────────────> player_creatures       tournaments
                              │                        │
maps ─────────────────> characters                wild_encounters ─────> battles
  │                           │
  └─────────────────> npcs    │                                         evolution
                        │     │
items ──────────────────┼─────┼──────────> inventory                   breeding
                        │     │
                        │   currency ──────────────────────────────> economy (shops/trade/auction)
                        │     │                                         │
                        └─────┼─────────────────────────────────> quests
                              │
                              └────────────────────────────────> tournaments
```

### Detailed Dependencies

| Module | Depends On | Depended On By |
|--------|------------|----------------|
| auth | — | characters, all authenticated modules |
| creature_species | — | player_creatures, wild_encounters, evolution, breeding |
| maps | — | characters, npcs, wild_encounters |
| items | — | inventory, battles (held items), evolution (item triggers), quests (item rewards), economy |
| characters | auth, maps | player_creatures, currency, npcs, quests, economy, tournaments |
| currency | characters | breeding, economy, tournaments |
| npcs | maps | quests |
| player_creatures | characters, creature_species | battles, wild_encounters, evolution, breeding |
| inventory | characters, items | quests, economy |
| wild_encounters | maps, creature_species, player_creatures | battles |
| battles | player_creatures, creature_species | tournaments, wild_encounters |
| evolution | creature_species, player_creatures | — |
| breeding | creature_species, player_creatures, currency | — |
| quests | npcs, items, currency, creature_species, player_creatures | — |
| economy | items, currency, characters | — |
| tournaments | characters, currency, battles | — |

## Service Communication Patterns

### Pattern 1: Direct Service Call (primary)

Services in the same transaction share the same `AsyncSession`. One service instantiates another directly.

```python
# In route handler
async with db_session_maker as session:
    character_service = PlayerCharacterService(session)
    currency_service = CurrencyService(session)

    character = await character_service.create(user_id, data)
    await currency_service.credit(character.id, "GOLD", settings.economy.starting_gold, reason="CHARACTER_CREATION")

    await session.commit()
```

**When to use**: Cross-module operations that must be atomic (character creation + starting currency, quest completion + rewards, trade settlement).

### Pattern 2: Event Bus (for cross-cutting concerns)

Decoupled notification for events that trigger side effects across multiple modules. Handlers run in the same transaction.

```python
# Emitting
await event_bus.emit(CreatureCaptured(character_id=..., species_id=..., creature_id=...))

# Subscribing (registered at startup)
@event_bus.subscribe(CreatureCaptured)
async def on_creature_captured(event: CreatureCaptured, session: AsyncSession) -> None:
    trigger_service = QuestTriggerService(session)
    await trigger_service.process_event("creature_capture", event.character_id, {"species_id": str(event.species_id)})
```

**When to use**: Events that may interest multiple modules (creature capture -> quest progress + daily challenge + achievement). See [events.md](events.md).

### Pattern 3: Protocol Types (duck typing)

For loose coupling where a service needs only a subset of another module's data. Define a Protocol in the consuming module.

```python
# In breeding module
from typing import Protocol

class HasEggGroups(Protocol):
    egg_groups: list[str]

class HasGender(Protocol):
    gender: str | None

# BreedingService accepts any object matching the protocol
def check_compatibility(creature_a: HasEggGroups & HasGender, creature_b: HasEggGroups & HasGender) -> bool:
    ...
```

**When to use**: When a service needs only a few fields from another module's entity, avoiding a full import dependency.

## Circular Dependency Prevention

### Rules

1. **Tier ordering**: modules only import from the same or lower tier, never upward
2. **No cross-tier service imports**: Tier 3 modules never import each other's services
3. **Event bus for cross-cutting**: if module A and module B both react to the same event, they subscribe independently
4. **Protocol types for loose coupling**: instead of importing a model from another module, define a local Protocol
5. **Route handler orchestration**: the route handler is the composition root; it instantiates services from multiple modules and coordinates them

### Example: Quest Completion + Rewards

```python
# quests/routers.py — route handler orchestrates cross-module calls
@router.post("/{quest_id}/complete")
@inject
async def complete_quest(quest_id: UUID, ..., db_session_maker: ...):
    async with db_session_maker as session:
        quest_service = QuestService(session)
        reward_service = QuestRewardService(session)
        currency_service = CurrencyService(session)
        inventory_service = PlayerInventoryService(session)
        creature_service = PlayerCreatureService(session)

        quest = await quest_service.complete(character_id, quest_id, branch_choice)
        rewards = await reward_service.grant_rewards(
            quest, character_id, currency_service, inventory_service, creature_service
        )

        await session.commit()
        return QuestCompletedDTO(quest=quest, rewards=rewards)
```

## Module File Structure

### Standard Module

```
src/modules/characters/
├── __init__.py          # Export router
├── models.py            # SQLAlchemy models (PlayerCharacter, RebateAccount)
├── dto.py               # Pydantic DTOs (Create/Read/Update variants)
├── repositories.py      # BaseRepository subclass
├── services.py          # Business logic (PlayerCharacterService)
└── routers.py           # FastAPI routes with @inject
```

### Complex Module (battles)

```
src/modules/battles/
├── __init__.py
├── models.py            # Battle, BattleTurn
├── dto.py
├── repositories.py
├── services/
│   ├── __init__.py
│   ├── battle_service.py     # Battle lifecycle
│   ├── damage_calculator.py  # Damage formula + modifiers
│   ├── turn_resolver.py      # Turn order + action resolution
│   └── stat_stages.py        # Stat stage multiplier logic
├── routers.py
├── constants.py         # Type chart, stat stage table, formulas
└── ws_handler.py        # WebSocket battle message handler
```

### Module with Sub-services (auth)

```
src/modules/auth/
├── __init__.py
├── models.py            # User, Role, Permission, UserRole, RolePermission
├── dto.py
├── repositories.py
├── services/
│   ├── __init__.py
│   ├── auth_service.py       # Login orchestration
│   ├── jwt_service.py        # Token creation/validation
│   ├── ton_proof_service.py  # TON wallet verification
│   ├── telegram_auth_service.py  # Telegram Login verification
│   └── rbac_service.py       # Role/permission management
├── dependencies.py      # CurrentUser, OptionalUser, require_permission
└── routers.py
```

### Module with Sub-services (economy)

```
src/modules/economy/
├── __init__.py
├── models.py            # Shop, ShopItem, Trade, TradeItem, AuctionListing, AuctionBid
├── dto.py
├── repositories.py
├── services/
│   ├── __init__.py
│   ├── shop_service.py           # Buy/sell operations
│   ├── trading_service.py        # Trade settlement + validation
│   ├── auction_service.py        # Listing/bidding/buyout
│   └── auction_settlement.py     # Batch settlement of expired auctions
├── routers.py
└── ws_handler.py        # WebSocket trade message handler
```

## Implementation Order per Module

Each module follows this implementation sequence:

1. **Models** (`models.py`) — SQLAlchemy models extending SAModel
2. **Migration** — `uv run alembic revision --autogenerate -m "add_<module>_tables"`
3. **DTOs** (`dto.py`) — Pydantic schemas (Create, Read, Update variants)
4. **Repositories** (`repositories.py`) — Data access layer extending BaseRepository
5. **Services** (`services.py` or `services/`) — Business logic
6. **Routes** (`routers.py`) — FastAPI endpoints with `@inject`
7. **Tests** — Unit tests first, then integration tests
8. **Registration** — Add router to `v1_router` in `src/core/api/routers.py`

## Module Implementation Order (project-wide)

Build modules in tier order, within each tier in dependency order:

### Phase 1: Tier 0 (Foundational)
1. `auth` — users, roles, permissions, JWT, RBAC
2. `creature_species` — species, abilities, types, natures
3. `maps` — maps, portals, collision
4. `items` — item templates

### Phase 2: Tier 1 (Character Layer)
5. `characters` — player characters, rebate accounts
6. `currency` — currency accounts, transactions
7. `npcs` — NPCs, dialogue trees

### Phase 3: Tier 2 (Game Objects)
8. `player_creatures` — creature instances, party, moves, starters
9. `inventory` — player inventory, item usage
10. `wild_encounters` — spawn zones, encounter mechanics

### Phase 4: Tier 3 (Workflows)
11. `battles` — battle system, damage calc, WebSocket
12. `evolution` — evolution triggers, stat recalculation
13. `breeding` — eggs, hatching, on-chain breeding
14. `quests` — quest templates, triggers, rewards
15. `economy` — shops, trading, auctions
16. `tournaments` — brackets, matches, prizes

### Phase 5: Cross-cutting
17. Event bus integration
18. WebSocket connection manager
19. End-to-end integration tests
