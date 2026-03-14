# Project Structure

This page maps every directory and key file in the repository. Use it as a reference when navigating the codebase or adding new modules.

## Top-Level Layout

```
tokemons-api/
├── main.py                 # ASGI entry point
├── pyproject.toml          # Dependencies, tooling config
├── Makefile                # fmt, lint, test, db shortcuts
├── alembic.ini             # Alembic migration config
├── Dockerfile              # Production container image
├── k8s/                    # Kubernetes manifests
├── migrations/             # Alembic revision scripts
│   ├── env.py
│   └── versions/
├── scripts/                # Seed data, maintenance utilities
├── src/                    # Application source code
├── tests/                  # Unit, integration, benchmark tests
└── docs/
    ├── specs/              # Feature specifications (15 modules)
    └── architecture/       # System design, ADRs
```

The entry point is a two-line file:

```python
# main.py
from src.core.asgi import get_app

app = get_app()
```

`get_app()` assembles the full FastAPI application: middleware, exception handlers, DI container, event bus, and all module routers.

## `src/core/` -- Infrastructure Layer

```
src/core/
├── asgi.py                 # App factory, middleware stack, lifespan
├── di.py                   # Dishka DI integration (inject, DishkaRoute)
├── constants.py            # Game time periods (dawn/day/dusk/night)
├── exceptions.py           # AppError hierarchy
├── http.py                 # AsyncClient singleton
├── openapi.py              # Custom OpenAPI schema with BearerAuth
├── swagger.py              # Swagger UI with TON Connect wallet button
├── api/
│   └── routers.py          # v1_router, module registration, /v1/health
├── dependencies/
│   └── utils.py            # UUID/email validation helpers
├── events/
│   ├── bus.py              # EventBus -- in-process async pub/sub
│   ├── events.py           # Event dataclasses (CreatureCaptured, BattleCompleted, ...)
│   └── registry.py         # register_event_handlers() -- wires handlers at startup
├── middleware/
│   ├── request_id.py       # X-Request-ID generation + loguru binding
│   └── rate_limit.py       # Sliding-window rate limiter (per-IP, per-account)
├── types/
│   ├── dto.py              # BaseDTO, PaginatedResponse[T]
│   ├── repositories.py     # BaseRepository[Model, CreateDTO, ReadDTO]
│   └── singleton.py        # SingletonMeta metaclass
└── ws/
    ├── connection_manager.py   # One WebSocket per character
    ├── disconnect_manager.py   # Grace period before battle forfeit
    ├── handler.py              # /v1/ws/game endpoint logic
    ├── models.py               # WSMessage, WSResponse
    └── constants.py            # WS close codes (4001, 4003, ...)
```

### Key Subsystems

**`asgi.py`** creates the FastAPI app, registers middleware in order (RequestID -> RateLimit -> CORS), sets up Sentry, mounts the event bus, and starts background tasks via the lifespan handler.

**`events/`** implements an in-process event bus. Services emit events; handlers run in the same database transaction:

```python
# src/core/events/bus.py
class EventBus:
    async def emit[E](self, event: E, session: AsyncSession) -> None:
        handlers = self._handlers.get(type(event), [])
        for handler in handlers:
            await handler(event, session)
```

**`types/`** provides base classes that every module inherits from. `BaseDTO` configures `from_attributes=True` for ORM mapping. `BaseRepository` provides `get_paginated()`, `save()`, `get_by_id_or_raise()`, and `delete()`.

**`ws/`** manages real-time communication. `ConnectionManager` holds one WebSocket per character. `DisconnectManager` gives players a grace period to reconnect before forfeiting a battle.

## `src/db/` -- Database Layer

```
src/db/
├── base.py       # SAModel (DeclarativeBase + PostgreSQL naming conventions)
└── session.py    # AsyncSessionMaker (asyncpg engine + async_sessionmaker)
```

`SAModel` is the base class for all SQLAlchemy models. It enforces PostgreSQL naming conventions for indexes, constraints, and foreign keys:

```python
# src/db/base.py
POSTGRES_NAMING_CONVENTION = {
    "ix": "%(table_name)s_%(column_0_N_name)s_idx",
    "uq": "%(table_name)s_%(column_0_N_name)s_key",
    "ck": "%(table_name)s_%(constraint_name)s_check",
    "fk": "%(table_name)s_%(column_0_name)s_fkey",
    "pk": "%(table_name)s_pkey",
}
```

`AsyncSessionMaker` creates database sessions. In routers it is used as an async context manager. Services receive the session but never call `commit()` -- the router does that once after all work is done.

## `src/modules/` -- Feature Modules

Every module follows the same internal structure:

```
src/modules/<name>/
├── __init__.py       # Exports router
├── models.py         # SQLAlchemy models (extend SAModel)
├── dto.py            # Pydantic DTOs (extend BaseDTO)
├── repositories.py   # Data access (extend BaseRepository)
├── services.py       # Business logic (or services/ directory for complex modules)
└── routers.py        # FastAPI endpoints (or routers/ directory)
```

### Module List

| Module | Purpose |
|--------|---------|
| `auth` | Users, roles, permissions, JWT tokens, TON/Telegram auth, RBAC |
| `characters` | Player characters, rebate accounts |
| `creature_species` | Species catalog, abilities, types, natures, evolution chains |
| `currency` | Currency accounts, transactions, balance operations |
| `maps` | Game maps, portals, tile collision |
| `items` | Item templates and definitions |
| `npcs` | Non-player characters, dialogue trees |
| `player_creatures` | Creature instances, party management, moves, starters |
| `inventory` | Player inventory, item usage and effects |
| `wild_encounters` | Spawn zones, encounter mechanics, capture logic |
| `battles` | Battle system, damage calculator, turn resolution, WebSocket handler |
| `battle_challenges` | PvP challenge lifecycle, expiration tasks |
| `evolution` | Evolution triggers, stat recalculation |
| `breeding` | Eggs, hatching, on-chain breeding |
| `quests` | Quest templates, triggers, branching, rewards |
| `economy` | Shops, player-to-player trading, auctions |
| `bot` | Telegram bot integration, webhooks, notifications |

Complex modules split `services.py` into a directory. For example, `battles` has `battle_service.py`, `damage_calculator.py`, `turn_resolver.py`, and `stat_stages.py`. Modules with WebSocket interactions have a `ws_handler.py` file.

## Tier System

Modules are organized into 4 dependency tiers. Higher tiers depend on lower tiers. Dependencies never flow upward.

```
Tier 0 -- Foundational       auth, creature_species, maps, items
Tier 1 -- Character Layer     characters, currency, npcs
Tier 2 -- Game Objects        player_creatures, inventory, wild_encounters
Tier 3 -- Workflows           battles, battle_challenges, evolution,
                              breeding, quests, economy, bot
```

### Dependency Rules

1. A module only imports from its own tier or a lower tier.
2. Tier 3 modules never import each other's services.
3. Cross-cutting concerns use the event bus, not direct imports.
4. The route handler is the composition root -- it instantiates services from multiple modules.

### Dependency Table

| Tier | Module | Depends On |
|------|--------|------------|
| 0 | `auth` | -- |
| 0 | `creature_species` | -- |
| 0 | `maps` | -- |
| 0 | `items` | -- |
| 1 | `characters` | `auth`, `maps` |
| 1 | `currency` | `characters` |
| 1 | `npcs` | `maps` |
| 2 | `player_creatures` | `characters`, `creature_species` |
| 2 | `inventory` | `characters`, `items` |
| 2 | `wild_encounters` | `maps`, `creature_species`, `player_creatures` |
| 3 | `battles` | `player_creatures`, `creature_species` |
| 3 | `evolution` | `creature_species`, `player_creatures` |
| 3 | `breeding` | `creature_species`, `player_creatures`, `currency` |
| 3 | `quests` | `npcs`, `items`, `currency`, `creature_species`, `player_creatures` |
| 3 | `economy` | `items`, `currency`, `characters` |

## `tests/` Layout

```
tests/
├── conftest.py         # Session-scoped DB, transaction rollback, api_client
├── factories/          # Factory functions for test data (one file per module)
├── mimic/
│   ├── session.py      # FakeSessionMaker for unit tests
│   └── repo_helpers.py # Repository test helpers
├── unit/
│   ├── test_config.py  # Settings validation tests
│   ├── core/           # EventBus, rate limiter, WS manager tests
│   └── modules/        # Service-level tests (one directory per module)
├── integration/        # Full HTTP tests via api_client (one file per module)
└── benchmark/          # Performance tests
```

**Unit tests** run without a database. They use `FakeSessionMaker` and mock repositories. Each module has its own directory under `tests/unit/modules/`.

**Integration tests** hit the full HTTP stack through `api_client`. Each test runs inside a database transaction that rolls back after the test. Test files are named `test_<module>.py`.

**Factories** create valid model instances for tests. Each module has a factory file (e.g., `tests/factories/characters.py`).

## Key Files Reference

| File | Purpose |
|------|---------|
| `main.py` | ASGI entry point: `app = get_app()` |
| `src/config.py` | Pydantic `BaseSettings`, env delimiter `__` |
| `src/core/asgi.py` | App factory, middleware, exception handlers, lifespan |
| `src/core/api/routers.py` | `v1_router`, module registration, `GET /v1/health` |
| `src/core/di.py` | Dishka DI: `inject()` decorator, `DishkaRoute` |
| `src/core/exceptions.py` | `AppError`, `NotFoundError`, `ConflictError`, `ValidationError` |
| `src/core/types/dto.py` | `BaseDTO`, `PaginatedResponse[T]` |
| `src/core/types/repositories.py` | `BaseRepository[Model, CreateDTO, ReadDTO]` |
| `src/core/events/bus.py` | `EventBus` -- in-process async event bus |
| `src/core/events/registry.py` | `register_event_handlers()` -- startup wiring |
| `src/core/ws/handler.py` | WebSocket endpoint logic for `/v1/ws/game` |
| `src/db/base.py` | `SAModel` -- DeclarativeBase with PG naming |
| `src/db/session.py` | `AsyncSessionMaker` -- engine + session factory |
| `tests/conftest.py` | `session`, `api_client`, `test_app` fixtures |
| `tests/mimic/session.py` | `FakeSessionMaker` for unit tests |

## See Also

- [Module architecture](../../../architecture/modules.md) -- dependency graph, communication patterns, adding new modules
- [System overview](../../../architecture/overview.md) -- tech stack, design principles, request lifecycle
- [Database design](../../../architecture/database.md) -- ER diagram, indexes, migrations
