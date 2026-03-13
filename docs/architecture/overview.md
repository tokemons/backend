# System Overview

Tokemons API is a game server in Tokemon style with multi-auth (TON wallet + Telegram), 15 modules, 214 business rules, and 156 endpoints.

## System Context

```mermaid
C4Context
    title System Context Diagram — Tokemons API

    Person(player, "Player", "Interacts via web/mobile client")
    Person(admin, "Admin", "Manages game configuration and moderation")

    System(api, "Tokemons API", "FastAPI game server: battles, trades, quests, breeding")

    System_Ext(postgres, "PostgreSQL 15+", "Primary data store")
    System_Ext(ton, "TON Blockchain", "Wallet auth, on-chain breeding, NFT creatures")
    System_Ext(telegram, "Telegram Login", "Alternative auth provider")
    System_Ext(sentry, "Sentry", "Error tracking and performance monitoring")

    Rel(player, api, "HTTPS / WebSocket")
    Rel(admin, api, "HTTPS (admin endpoints)")
    Rel(api, postgres, "asyncpg")
    Rel(api, ton, "TON Connect proof verification")
    Rel(api, telegram, "HMAC-SHA256 auth verification")
    Rel(api, sentry, "Error & performance data")
```

## Design Principles

| Principle | Description |
|-----------|-------------|
| **Async everywhere** | All DB operations, API calls, and I/O use `async/await`. No blocking calls in the event loop. |
| **Tier isolation** | Modules are organized into 4 dependency tiers. Dependencies flow strictly downward; no upward or circular imports. See [modules.md](modules.md). |
| **Route = transaction boundary** | Each HTTP request gets one `AsyncSession`, performs all work, issues one `commit()`. Services never commit. See [transactions-and-sessions.md](transactions-and-sessions.md). |
| **Config-driven** | Every balance-affecting number, timeout, and threshold is configurable via environment variables with sensible defaults. See [configuration.md](configuration.md). |
| **Strict typing** | Full mypy strict mode. All function signatures, return types, and generics are explicitly typed. |
| **Custom exceptions** | Domain errors use `AppError` hierarchy (`NotFoundError`, `ConflictError`, `ValidationError`, `RateLimitExceededError`) — never raw HTTP exceptions. |

## Tech Stack

| Component | Technology | Version | Rationale |
|-----------|-----------|---------|-----------|
| Framework | FastAPI + Uvicorn | 0.115+ | Async ASGI, auto-generated OpenAPI docs, dependency injection |
| ORM | SQLAlchemy 2.0 async | 2.0+ | Mature async support, DeclarativeBase, type-safe queries |
| DB Driver | asyncpg | 0.30+ | Fastest PostgreSQL driver for Python asyncio |
| Database | PostgreSQL | 15+ | JSONB support, robust constraints, mature ecosystem |
| DI Container | dependency-injector | 4.x | DeclarativeContainer, wiring to packages, Factory/Singleton providers |
| Validation | Pydantic v2 | 2.x | BaseSettings for config, BaseModel for DTOs, `from_attributes` mode |
| Migrations | Alembic | 1.x | Async-compatible, autogenerate from models, revision chains |
| Auth | PyJWT + TON Connect + Telegram Login | — | JWT access/refresh in HTTP-only cookies, multi-provider auth |
| Real-time | WebSocket (Starlette) | — | Native FastAPI WebSocket support, single endpoint design |
| Monitoring | Sentry SDK | 2.x | asyncio, asyncpg, SQLAlchemy, loguru integrations |
| Logging | Loguru | 0.7+ | Structured logging, `request_id` context binding, custom formatting |
| Testing | pytest + pytest-asyncio + httpx | — | Async fixtures, ASGI test client, transaction rollback strategy |

## Directory Structure

```
tokemons-api/
├── main.py                          # ASGI entry point: app = get_app()
├── alembic.ini                      # Alembic configuration
├── alembic/                         # Migration scripts
│   ├── env.py
│   └── versions/
├── src/
│   ├── config.py                    # Pydantic BaseSettings, env delimiter __
│   ├── core/
│   │   ├── api/
│   │   │   ├── __init__.py          # core_router export
│   │   │   └── routers.py           # v1_router, GET /v1/health, module registration
│   │   ├── asgi.py                  # App factory, middleware stack, exception handlers
│   │   ├── dependencies/
│   │   │   └── containers.py        # DI container (dependency-injector)
│   │   ├── exceptions.py            # AppError, NotFoundError, ConflictError, etc.
│   │   ├── middleware/
│   │   │   ├── rate_limit.py        # Token bucket rate limiter (in-memory)
│   │   │   └── request_id.py        # UUID generation + loguru binding
│   │   └── types/
│   │       ├── dto.py               # BaseDTO, PaginatedResponse[T]
│   │       └── repositories.py      # BaseRepository[Model, CreateDTO, ReadDTO]
│   ├── db/
│   │   ├── base.py                  # SAModel (DeclarativeBase, PG naming conventions)
│   │   └── session.py               # AsyncSessionMaker (engine + async_sessionmaker)
│   └── modules/                     # Feature modules (see modules.md)
│       ├── auth/
│       ├── characters/
│       ├── creature_species/
│       └── ...
├── tests/
│   ├── conftest.py                  # session, api_client, test_app fixtures
│   ├── mimic/
│   │   └── session.py               # FakeSessionMaker for unit tests
│   ├── unit/
│   │   └── modules/
│   └── integration/
└── docs/
    ├── specs/                       # Feature specifications (15 files)
    └── architecture/                # This directory
```

## Tier System

Modules are organized into 4 dependency tiers. Higher tiers may depend on lower tiers, never the reverse.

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
    maps --> characters
    maps --> npcs
    maps --> encounters
    items --> inventory
    items --> economy

    characters --> creatures
    characters --> currency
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

    battles --> tournaments
```

See [modules.md](modules.md) for the full dependency matrix and communication patterns.

## Request Lifecycle

```mermaid
sequenceDiagram
    participant C as Client
    participant RID as RequestIDMiddleware
    participant RL as RateLimitMiddleware
    participant CORS as CORSMiddleware
    participant R as Router
    participant S as Service
    participant Repo as Repository
    participant DB as PostgreSQL

    C->>RID: HTTP Request
    RID->>RID: Generate/extract X-Request-ID
    RID->>RL: Forward request
    RL->>RL: Check token bucket (per-IP)
    alt Rate limited
        RL-->>C: 429 Too Many Requests
    end
    RL->>CORS: Forward request
    CORS->>R: Forward request

    R->>R: async with db_session_maker as session
    R->>S: Service(session).do_work()
    S->>Repo: Repository(session).save(data)
    Repo->>DB: INSERT/UPDATE (flush)
    DB-->>Repo: OK
    Repo-->>S: ReadDTO
    S-->>R: Result
    R->>DB: session.commit()
    DB-->>R: OK

    R-->>C: JSON Response + X-Request-ID
```
