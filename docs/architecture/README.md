# Architecture Overview

Tokemons API — game server in Pokemon style with multi-auth (TON wallet + Telegram), 15 modules, 214 business rules, 156 endpoints.

## Tech Stack

- **Framework**: FastAPI + Uvicorn (async ASGI)
- **ORM**: SQLAlchemy 2.0 async (asyncpg driver)
- **Database**: PostgreSQL 15+
- **DI**: dependency-injector (DeclarativeContainer, wired to `src` package)
- **Validation**: Pydantic v2 (BaseSettings for config, BaseDTO for data transfer)
- **Migrations**: Alembic (async, autogenerate)
- **Auth**: JWT (access + refresh tokens, HTTP-only cookies)
- **Real-time**: WebSocket (battles, trades)
- **Monitoring**: Sentry (asyncio, asyncpg, SQLAlchemy, loguru integrations)
- **Logging**: Loguru with request_id context binding

## Architecture Documents

| Document | Description |
|----------|-------------|
| [database.md](database.md) | ER-map (~35 tables), cascade strategy, index strategy, JSONB usage |
| [modules.md](modules.md) | Module dependency graph, service communication patterns, implementation order |
| [auth.md](auth.md) | JWT flow, FastAPI dependencies, RBAC, permission guards, token lifecycle |
| [events.md](events.md) | In-process async event bus, event types, transactional integrity |
| [websocket.md](websocket.md) | Single WS endpoint, connection management, battle/trade sessions |
| [transactions.md](transactions.md) | Transaction boundaries, session management, savepoints |
| [configuration.md](configuration.md) | Config extension, env naming, game balance settings |
| [testing.md](testing.md) | Fixture hierarchy, cross-module tests, mock strategy |
| [trade-offs.md](trade-offs.md) | Key architectural decisions and their rationale |

## Module Tiers

The system is organized into 4 dependency tiers:

```
Tier 0 — Foundational (no game-domain dependencies)
├── auth (users, roles, permissions, JWT, RBAC)
├── creature_species (reference data: species, abilities, types)
├── maps (maps, portals, collision, weather)
└── items (item templates)

Tier 1 — Character Layer (depends on Tier 0)
├── characters (player characters, position, rebate accounts)
├── currency (accounts, transactions, economy config)
└── npcs (NPCs, dialogue trees, quest indicators)

Tier 2 — Game Objects (depends on Tier 0-1)
├── player_creatures (creature instances, party, moves, starters)
├── inventory (player item ownership, use effects)
└── wild_encounters (spawn zones, encounter triggers)

Tier 3 — Workflows (depends on Tier 0-2)
├── battles (turn-based PVP/PVE combat, WebSocket)
├── evolution (trigger-based species change)
├── breeding (eggs, hatching, on-chain breeding)
├── quests (templates, steps, triggers, rewards)
├── economy (shops, trading, auctions)
└── tournaments (brackets, matches, prizes)
```

## Key Patterns

- **Route handler = transaction boundary**: one `async with db_session_maker` per request, one `await session.commit()` at the end
- **Services take AsyncSession**: instantiated in route handlers, share the same session for atomicity
- **BaseRepository[Model, CreateDTO, ReadDTO]**: generic data access with `get_all()`, `get_paginated()`, `save()`, `save_bulk()`
- **PaginatedResponse[T]**: standard wrapper for list endpoints with `items`, `total`, `limit`, `offset`, `has_more`
- **Custom exceptions**: `AppError`, `NotFoundError`, `ConflictError`, `ValidationError`, `RateLimitExceededError`
- **Request ID middleware**: UUID per request, bound to loguru context, returned in `X-Request-ID` header
- **Rate limiting**: token bucket algorithm, per-IP, configurable via `RATE_LIMIT__*` env vars

## Directory Structure

```
src/
├── config.py                    # Pydantic BaseSettings with nested models
├── core/
│   ├── api/
│   │   ├── __init__.py          # core_router export
│   │   └── routers.py           # v1_router + module registration
│   ├── asgi.py                  # FastAPI app factory, middleware, exception handlers
│   ├── dependencies/
│   │   └── containers.py        # DI container (dependency-injector)
│   ├── exceptions.py            # Custom exception hierarchy
│   ├── middleware/
│   │   ├── rate_limit.py        # Token bucket rate limiter
│   │   └── request_id.py        # Request ID generation + loguru binding
│   └── types/
│       ├── dto.py               # BaseDTO, PaginatedResponse
│       └── repositories.py      # BaseRepository, PaginatedResult
├── db/
│   ├── base.py                  # SAModel (DeclarativeBase with PG naming conventions)
│   └── session.py               # AsyncSessionMaker (engine + sessionmaker)
└── modules/                     # Feature modules (see modules.md)
    ├── auth/
    ├── characters/
    ├── creature_species/
    ├── ...
```
