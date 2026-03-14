# Tokemons API — Developer Documentation

Tokemons API is an async FastAPI application with 15+ modules, ~156 REST endpoints, WebSocket support for real-time battles and trades, an in-process event bus for cross-module communication, and Dishka-based dependency injection. This documentation covers everything you need to understand, extend, and debug the codebase.

**[Русская версия](../ru/README.md)**

---

## Getting Started

- [Local Development Setup](getting-started/setup.md) — Install prerequisites, configure environment variables, start the server, and run the test suite.
- [Project Structure](getting-started/project-structure.md) — Map of every directory and key file in the repository.
- [Walkthrough](getting-started/walkthrough.md) — End-to-end walkthrough of a feature from request to response.

## Core Concepts

- [Request Lifecycle](core-concepts/request-lifecycle.md) — Middleware chain, session acquisition, service delegation, and single-commit rule.
- [Module Pattern](core-concepts/module-pattern.md) — Five-layer architecture (models, DTOs, repositories, services, routers) and inter-module communication rules.
- [Dependency Injection](core-concepts/dependency-injection.md) — Dishka providers, scopes, route classes, and test overrides.
- [Database](core-concepts/database.md) — PostgreSQL conventions, SQLAlchemy async, asyncpg, naming conventions, and transaction patterns.
- [Authentication and Authorization](core-concepts/auth.md) — Three auth providers, JWT in HttpOnly cookies, and RBAC permission model.
- [Error Handling](core-concepts/error-handling.md) — AppError hierarchy, JSON error format, and how to raise errors in services.
- [Event System](core-concepts/event-system.md) — Decoupled cross-module communication within a single database transaction.
- [WebSocket Protocol](core-concepts/websocket.md) — Connection lifecycle, message format, timer mechanics, and reconnect behavior for battles and trades.
- [Rate Limiting](core-concepts/rate-limiting.md) — Three-level sliding window rate limiter, 429 handling, and tuning via configuration.
- [Configuration](core-concepts/configuration.md) — Pydantic BaseSettings, environment variables, game-balance tuning, and defaults.
- [Battle Engine](core-concepts/battle-engine.md) — Turn-based PVP/PVE resolution, damage calculation, weather, statuses, abilities, and held items.
- [Creature System](core-concepts/creature-system.md) — Species, player-owned creatures, stat calculation, natures, moves, and parties.
- [Evolution and Breeding](core-concepts/evolution-and-breeding.md) — Evolution triggers, breeding rules, egg hatching, and stat inheritance.
- [Game Economy](core-concepts/game-economy.md) — Two currencies, NPC shops, player trading, auction house, and append-only audit trail.
- [Bot Integration](core-concepts/bot-integration.md) — Telegram bot via aiogram, webhook processing, battle challenges, inline cards, and notifications.

## Guides

- [Creating a Module](guides/creating-module.md) — Step-by-step guide to building a new module from scratch.
- [Writing Tests](guides/writing-tests.md) — Test structure, fixtures, conventions, and patterns for unit and integration tests.
- [Adding Endpoints](guides/adding-endpoints.md) — Adding a new endpoint to an existing module, from DTO to route handler.
- [Database Migrations](guides/database-migrations.md) — Creating, running, reviewing, and rolling back Alembic migrations.

---

## Quick Links

- **Swagger UI** — `/docs` (available when the server is running)
- **[Feature Specs](../../specs/README.md)** — Full feature index (15 modules, 214 business rules, 156 endpoints)
- **[Architecture](../../architecture/README.md)** — System overview, ADRs, database ER diagram, and design principles
