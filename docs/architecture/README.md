# Architecture Documentation

Tokemons API — game server in Tokemon style with multi-auth (TON wallet + Telegram), 15 modules, 214 business rules, 156 endpoints.

## Documents

| Document | Description |
|----------|-------------|
| [overview.md](overview.md) | System context (C4), design principles, tech stack, directory structure, request lifecycle |
| [database.md](database.md) | ER diagram (~35 tables), cascade strategy, index strategy, JSONB usage, migrations |
| [modules.md](modules.md) | Tier system, dependency graph, communication patterns, implementation order |
| [auth-and-security.md](auth-and-security.md) | TON/Telegram auth flows, JWT lifecycle, RBAC, ban system, threat model |
| [real-time.md](real-time.md) | WebSocket endpoint, connection manager, message protocol, battle/trade sessions |
| [transactions-and-sessions.md](transactions-and-sessions.md) | Session lifecycle, flush vs commit, savepoints, WebSocket transaction pattern |
| [event-system.md](event-system.md) | In-process event bus, event catalog, handler registration, transactional integrity |
| [configuration.md](configuration.md) | Pydantic BaseSettings, full env vars reference, game balance tuning tables |
| [testing.md](testing.md) | Test structure, fixture hierarchy, mock strategy, CI pipeline |
| [observability.md](observability.md) | Loguru logging, request tracing, Sentry integration, health checks, error format |

## Architecture Decision Records

All significant architectural decisions are documented as ADRs in [adr/](adr/README.md).

| ADR | Title | Status |
|-----|-------|--------|
| [001](adr/001-in-memory-battle-state.md) | In-Memory Battle State | Accepted |
| [002](adr/002-single-websocket-endpoint.md) | Single WebSocket Endpoint | Accepted |
| [003](adr/003-hybrid-event-communication.md) | Hybrid Event Communication | Accepted |
| [004](adr/004-computed-stats-storage.md) | Computed Stats Storage | Accepted |
| [005](adr/005-balance-plus-audit-log.md) | Balance Field + Audit Log | Accepted |
| [006](adr/006-jsonb-vs-normalized.md) | JSONB vs Normalized Tables | Accepted |
| [007](adr/007-in-process-event-bus.md) | In-Process Event Bus | Accepted |
| [008](adr/008-cookie-based-jwt.md) | Cookie-Based JWT | Accepted |
| [009](adr/009-permissions-in-jwt-claims.md) | Permissions in JWT Claims | Accepted |
| [010](adr/010-one-session-per-request.md) | One AsyncSession per Request | Accepted |
| [011](adr/011-rate-limiter-strategy.md) | Rate Limiter Strategy | Proposed |
| [012](adr/012-dependency-injection-approach.md) | Dependency Injection Approach | Proposed |
| [013](adr/013-pagination-bounds.md) | Pagination Bounds | Proposed |
| [014](adr/014-jsonb-condition-semantics.md) | JSONB Condition Semantics | Proposed |
| [015](adr/015-stat-recalculation.md) | Stat Recalculation Strategy | Proposed |
| [016](adr/016-breeding-fee-model.md) | Breeding Fee Model | Proposed |
| [017](adr/017-lazy-engine-initialization.md) | Lazy Engine Initialization | Proposed |

## Quick Reference

### Key Patterns

- **Route handler = transaction boundary**: one `AsyncSession` per request, one `commit()` at the end
- **Services never commit**: `flush()` only, route handler owns the commit
- **BaseRepository[Model, CreateDTO, ReadDTO]**: generic CRUD with `get_all()`, `get_paginated()`, `save()`
- **PaginatedResponse[T]**: standard list response with `items`, `total`, `limit`, `offset`, `has_more`
- **Custom exceptions**: `AppError` → `NotFoundError`, `ConflictError`, `ValidationError`, `RateLimitExceededError`
- **Request ID**: UUID per request, bound to loguru, returned in `X-Request-ID` header

### Module Tiers

```
Tier 0 — Foundational: auth, creature_species, maps, items
Tier 1 — Character:    characters, currency, npcs
Tier 2 — Game Objects: player_creatures, inventory, wild_encounters
Tier 3 — Workflows:    battles, evolution, breeding, quests, economy, tournaments
```

### Commands

```bash
make                # fmt, lint, db, test
make ci             # full CI pipeline
uv run pytest -k unit -v
uv run pytest -k integration -v
uv run alembic upgrade head
uv run uvicorn main:app --host 0.0.0.0 --port 8000
```
