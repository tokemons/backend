# Module Architecture

15 modules organized into 4 dependency tiers. Dependencies flow strictly downward — no upward or circular dependencies.

## Dependency Graph

```mermaid
graph TD
    subgraph "Tier 0 — Foundational"
        auth[auth]
        species[creature_species]
        maps[maps]
        items[items]
    end

    subgraph "Tier 1 — Character Layer"
        characters[characters]
        currency[currency]
        npcs[npcs]
    end

    subgraph "Tier 2 — Game Objects"
        creatures[player_creatures]
        inventory[inventory]
        encounters[wild_encounters]
    end

    subgraph "Tier 3 — Workflows"
        battles[battles]
        evolution[evolution]
        breeding[breeding]
        quests[quests]
        economy[economy]
        tournaments[tournaments]
    end

    auth --> characters
    species --> creatures
    species --> encounters
    species --> evolution
    species --> breeding
    maps --> characters
    maps --> npcs
    maps --> encounters
    items --> inventory
    items --> economy
    items --> evolution
    items --> quests

    characters --> creatures
    characters --> currency
    characters --> npcs
    characters --> quests
    characters --> economy
    characters --> tournaments
    currency --> breeding
    currency --> economy
    currency --> tournaments
    npcs --> quests

    creatures --> battles
    creatures --> evolution
    creatures --> breeding
    creatures --> encounters
    inventory --> quests
    inventory --> economy
    encounters --> battles

    battles --> tournaments
```

## Dependency Matrix

| Module | Depends On | Depended On By |
|--------|------------|----------------|
| `auth` | — | characters, all authenticated modules |
| `creature_species` | — | player_creatures, wild_encounters, evolution, breeding |
| `maps` | — | characters, npcs, wild_encounters |
| `items` | — | inventory, evolution (item triggers), quests (item rewards), economy |
| `characters` | auth, maps | player_creatures, currency, npcs, quests, economy, tournaments |
| `currency` | characters | breeding, economy, tournaments |
| `npcs` | maps | quests |
| `player_creatures` | characters, creature_species | battles, wild_encounters, evolution, breeding |
| `inventory` | characters, items | quests, economy |
| `wild_encounters` | maps, creature_species, player_creatures | battles |
| `battles` | player_creatures, creature_species | tournaments |
| `evolution` | creature_species, player_creatures | — |
| `breeding` | creature_species, player_creatures, currency | — |
| `quests` | npcs, items, currency, creature_species, player_creatures | — |
| `economy` | items, currency, characters | — |
| `tournaments` | characters, currency, battles | — |

## Communication Patterns

Three patterns govern how modules communicate. See [ADR-003](adr/003-hybrid-event-communication.md).

### Pattern 1: Direct Service Call

Services in the same transaction share the same `AsyncSession`. The route handler instantiates multiple services and coordinates them.

```python
async with db_session_maker as session:
    character_service = PlayerCharacterService(session)
    currency_service = CurrencyService(session)

    character = await character_service.create(user_id, data)
    await currency_service.credit(character.id, "GOLD", settings.economy.starting_gold, reason="CHARACTER_CREATION")

    await session.commit()
```

**When to use**: Cross-module operations that must be atomic (character creation + starting currency, quest completion + rewards, trade settlement).

### Pattern 2: Event Bus

Decoupled notification for events with multiple independent listeners. Handlers run in the same transaction. See [event-system.md](event-system.md) and [ADR-007](adr/007-in-process-event-bus.md).

```python
# Emitting
await event_bus.emit(CreatureCaptured(character_id=..., species_id=..., creature_id=...), session)

# Handler (registered at startup)
async def on_creature_captured(event: CreatureCaptured, session: AsyncSession) -> None:
    trigger_service = QuestTriggerService(session)
    await trigger_service.process_event("creature_capture", event.character_id, {"species_id": str(event.species_id)})
```

**When to use**: Events that may interest multiple modules (creature capture → quest progress + daily challenge + achievement).

### Pattern 3: Protocol Types

For loose coupling where a service needs only a subset of another module's data. Define a `Protocol` in the consuming module.

```python
# In breeding module
from typing import Protocol

class HasEggGroups(Protocol):
    egg_groups: list[str]

class HasGender(Protocol):
    gender: str | None

def check_compatibility(creature_a: HasEggGroups & HasGender, creature_b: HasEggGroups & HasGender) -> bool:
    ...
```

**When to use**: When a service needs only a few fields from another module's entity, avoiding a full import dependency.

### Decision Table

| Scenario | Pattern | Rationale |
|----------|---------|-----------|
| Character creation + starting currency | Direct call | Single caller, sequential steps |
| Quest completion + grant rewards | Direct call | Single caller, must be atomic |
| Evolution + update species_id | Direct call | Single operation, one consumer |
| Battle completed + quest + currency + tournament | Event bus | Multiple independent listeners |
| Creature captured + quest + daily + achievement | Event bus | Cross-cutting concern |
| Item acquired from any source + quest trigger | Event bus | Multiple sources emit same event |
| Breeding compatibility check | Protocol types | Needs only egg_groups and gender |

## Circular Dependency Prevention

### Rules

1. **Tier ordering**: modules only import from the same or lower tier, never upward
2. **No cross-tier service imports**: Tier 3 modules never import each other's services
3. **Event bus for cross-cutting**: if module A and module B both react to the same event, they subscribe independently
4. **Protocol types for loose coupling**: instead of importing a model from another module, define a local Protocol
5. **Route handler orchestration**: the route handler is the composition root — it instantiates services from multiple modules and coordinates them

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

## Implementation Order

Build modules in tier order, within each tier in dependency order.

```mermaid
gantt
    title Module Implementation Phases
    dateFormat X
    axisFormat %s

    section Phase 1 — Tier 0
    auth                :p1a, 0, 1
    creature_species    :p1b, 0, 1
    maps                :p1c, 0, 1
    items               :p1d, 0, 1

    section Phase 2 — Tier 1
    characters          :p2a, after p1a, 1
    currency            :p2b, after p2a, 1
    npcs                :p2c, after p1c, 1

    section Phase 3 — Tier 2
    player_creatures    :p3a, after p2a, 1
    inventory           :p3b, after p2a, 1
    wild_encounters     :p3c, after p3a, 1

    section Phase 4 — Tier 3
    battles             :p4a, after p3a, 1
    evolution           :p4b, after p3a, 1
    breeding            :p4c, after p3a, 1
    quests              :p4d, after p2c, 1
    economy             :p4e, after p2b, 1
    tournaments         :p4f, after p4a, 1

    section Phase 5 — Cross-cutting
    event_bus           :p5a, after p4a, 1
    ws_manager          :p5b, after p4a, 1
    e2e_tests           :p5c, after p5a, 1
```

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

## Adding a New Module

1. Create module directory: `src/modules/<name>/`
2. Define models in `models.py` extending `SAModel`
3. Generate migration: `uv run alembic revision --autogenerate -m "add_<name>_tables"`
4. Define DTOs in `dto.py` extending `BaseDTO`
5. Implement repository in `repositories.py` extending `BaseRepository`
6. Implement service(s) in `services.py`
7. Define routes in `routers.py`
8. Register router in `src/core/api/routers.py`:
   ```python
   from src.modules.<name> import router as <name>_router
   v1_router.include_router(<name>_router)
   ```
9. Write unit tests in `tests/unit/modules/<name>/`
10. Write integration tests in `tests/integration/`
