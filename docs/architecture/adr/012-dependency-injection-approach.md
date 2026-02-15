# ADR-012: Dependency Injection Approach

**Status**: Proposed
**Date**: 2026-02-14

## Context

The project currently uses two DI mechanisms in parallel:

1. **dependency-injector** (`DeclarativeContainer` in `src/core/dependencies/containers.py`): provides `db_session_maker` via `Provide[Container.db_session_maker]` with `@inject` decorator.
2. **FastAPI native `Depends()`**: used for request-scoped dependencies (future `CurrentUser`, `OptionalUser`, `require_permission`).

This creates a split where some dependencies come from one system and others from another. Developers must understand both DI systems, their wiring, and their interactions. The container currently holds only one provider (`db_session_maker`), yet requires package-wide wiring (`WiringConfiguration(packages=["src"])`).

## Decision

Maintain the current hybrid approach for the MVP, but migrate toward pure FastAPI `Depends()` when adding new modules.

**Rationale for keeping dependency-injector temporarily**:
- The existing `Container.db_session_maker` pattern works and is tested
- `FakeSessionMaker` override in tests relies on `container.db_session_maker.override()`
- Rewriting DI mid-development adds risk without feature value

**Migration plan**:
1. New dependencies (EventBus, ConnectionManager, services) should use FastAPI `Depends()` with factory functions
2. When the auth module is implemented, `CurrentUser`/`OptionalUser` will use pure FastAPI `Depends()`
3. After the core modules stabilize, migrate `db_session_maker` to a FastAPI dependency and remove `dependency-injector`

**Target state** (post-migration):

```python
# src/core/dependencies/database.py
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionMaker() as session:
        yield session

Session = Annotated[AsyncSession, Depends(get_session)]
```

## Consequences

### Positive

- No breaking changes to existing code during MVP
- Clear migration path reduces risk
- New code uses idiomatic FastAPI patterns
- Testing becomes simpler (FastAPI dependency overrides are built-in)

### Negative

- Temporary inconsistency between old and new DI patterns
- Developers must understand both systems until migration is complete
- `WiringConfiguration(packages=["src"])` scans all modules at import time

## Alternatives Considered

### Alternative A: Migrate to pure FastAPI Depends() immediately

Rewrite `db_session_maker` injection and all test overrides now.

Why rejected: low-value refactoring that blocks feature development. The current system works correctly.

### Alternative B: Go all-in on dependency-injector

Register all future services (EventBus, auth dependencies, etc.) in the container.

Why rejected: dependency-injector's `@inject` + `Provide[]` syntax is more verbose than FastAPI's native `Depends()`. FastAPI's system is better integrated with its middleware, security dependencies, and OpenAPI generation.

### Alternative C: Use a third-party DI framework (e.g., dishka)

Replace both systems with a modern DI library.

Why rejected: adds another dependency and learning curve. FastAPI's built-in DI is sufficient for this project's needs.
