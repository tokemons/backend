# ADR-017: Lazy Engine Initialization

**Status**: Proposed
**Date**: 2026-02-14

## Context

The current `AsyncSessionMaker` in `src/db/session.py` creates the SQLAlchemy engine at **class definition time** (module import):

```python
class AsyncSessionMaker:
    _engine = create_async_engine(
        url=settings.db.get_url().get_secret_value(),
        ...
    )
    _sessionmaker = async_sessionmaker(bind=_engine, ...)
```

This causes several problems:

1. **Import-time side effect**: importing `AsyncSessionMaker` (or anything that transitively imports it) triggers engine creation, which attempts to connect to the database.
2. **Test interference**: tests must have a running database even for pure unit tests that never touch the DB, because the import chain reaches `session.py`.
3. **Config coupling**: the engine reads `settings.db` at import time, before any test fixture or environment override can modify the configuration.
4. **Container initialization**: `Container` imports `AsyncSessionMaker` at class definition, locking in the engine before the app factory runs.

## Decision

Move engine creation into the app factory (`get_app()`) using lazy initialization. The `AsyncSessionMaker` should accept an engine or URL at construction time rather than creating one as a class variable.

**Target implementation**:

```python
class AsyncSessionMaker:
    def __init__(self, engine: AsyncEngine) -> None:
        self._sessionmaker = async_sessionmaker(
            bind=engine, autoflush=False, autocommit=False,
        )

    def __call__(self) -> AsyncSession:
        return self._sessionmaker()

    async def __aenter__(self) -> AsyncSession:
        self._session = self._sessionmaker()
        return await self._session.__aenter__()

    async def __aexit__(self, *args) -> None:
        return await self._session.__aexit__(*args)
```

```python
# src/core/asgi.py
def get_app() -> FastAPIWrapper:
    engine = create_async_engine(
        url=settings.db.get_url().get_secret_value(),
        pool_size=8, max_overflow=4,
        pool_timeout=10, pool_recycle=300,
        pool_pre_ping=True,
    )
    container = Container()
    container.db_session_maker.override(
        providers.Factory(AsyncSessionMaker, engine=engine)
    )
    ...
```

## Consequences

### Positive

- No import-time database connections
- Unit tests can import any module without a running database
- Engine configuration can be overridden before creation
- Cleaner separation between configuration and runtime
- App factory has full control over engine lifecycle

### Negative

- Requires refactoring `AsyncSessionMaker` and `Container`
- Tests that use `FakeSessionMaker` may need minor adjustments
- The `settings` singleton is still created at import time (separate concern)

## Alternatives Considered

### Alternative A: Module-level lazy initialization with `__getattr__`

Use Python's module-level `__getattr__` to defer engine creation until first access.

Why rejected: clever but obscure. Makes the initialization order hard to reason about. Explicit initialization in the app factory is clearer.

### Alternative B: Keep current approach, mock in tests

Monkeypatch `AsyncSessionMaker._engine` in test fixtures.

Why rejected: fragile. Monkeypatching class variables requires import ordering discipline and breaks easily with refactoring.

### Alternative C: Environment-guarded initialization

Only create the engine if an environment variable (`DB__ENABLED=true`) is set.

Why rejected: introduces a flag that must be set correctly in every environment. The app factory approach is unconditional and straightforward.
