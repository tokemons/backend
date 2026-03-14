# Database

Every model, query, and transaction in Tokemons API runs through PostgreSQL, SQLAlchemy async, and asyncpg. This page covers all the conventions and patterns you need to work with the database layer.

## Stack

| Layer | Technology | Role |
|-------|-----------|------|
| RDBMS | PostgreSQL 15+ | Primary data store |
| ORM | SQLAlchemy 2.x (async) | Models, queries, session management |
| Driver | asyncpg | Async PostgreSQL wire protocol |
| Migrations | Alembic | Schema versioning |

The connection string is built from `DbSettings` in `src/config.py`:

```python
# src/config.py
class DbSettings(BaseModel):
    host: str = "localhost"
    port: int = 5432
    name: str = "postgres"
    username: str = "postgres"
    password: SecretStr = SecretStr("postgres")

    def get_url(
        self,
        scheme: Literal["postgres", "postgresql", "postgresql+asyncpg"] = "postgresql+asyncpg",
        db_name: str | None = None,
    ) -> SecretStr:
        pwd = self.password.get_secret_value()
        name = db_name or self.name
        return SecretStr(f"{scheme}://{self.username}:{pwd}@{self.host}:{self.port}/{name}")
```

Override via environment variables with double-underscore delimiter: `DB__HOST`, `DB__PORT`, `DB__NAME`, `DB__USERNAME`, `DB__PASSWORD`.

## SAModel

All models inherit from `SAModel`. It sets PostgreSQL naming conventions and maps Python types to PostgreSQL types automatically.

```python
# src/db/base.py
POSTGRES_NAMING_CONVENTION = {
    "ix": "%(table_name)s_%(column_0_N_name)s_idx",
    "uq": "%(table_name)s_%(column_0_N_name)s_key",
    "ck": "%(table_name)s_%(constraint_name)s_check",
    "fk": "%(table_name)s_%(column_0_name)s_fkey",
    "pk": "%(table_name)s_pkey",
}

class SAModel(DeclarativeBase):
    __tablename__: str
    metadata = MetaData(naming_convention=POSTGRES_NAMING_CONVENTION)
    type_annotation_map: ClassVar[dict[type, Any]] = {
        datetime: DateTime(timezone=True),
        uuid.UUID: UUID,
    }
```

The `type_annotation_map` handles two things:

- `datetime` fields always become `DateTime(timezone=True)` columns. No timezone-naive timestamps in the database.
- `uuid.UUID` fields map to PostgreSQL native `UUID` type.

### Constraint naming

| Type | Pattern | Example |
|------|---------|---------|
| Primary key | `<table>_pkey` | `player_creatures_pkey` |
| Foreign key | `<table>_<column>_fkey` | `player_creatures_species_id_fkey` |
| Unique | `<table>_<columns>_key` | `users_public_key_key` |
| Index | `<table>_<columns>_idx` | `player_creatures_owner_character_id_idx` |
| Check | `<table>_<name>_check` | `currency_accounts_balance_check` |

### Model conventions

```python
# src/modules/characters/models.py
class PlayerCharacter(SAModel):
    __tablename__ = "player_characters"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"),
        unique=True,
        index=True,
    )
    display_name: Mapped[str] = mapped_column(String(50), unique=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
```

Follow these rules for every model:

- Table names are **plural**, **snake_case** (`player_creatures`, not `PlayerCreature`).
- Every table has a UUID `id` primary key with `default=uuid.uuid4`.
- Timestamp columns use `server_default=func.now()`. The `updated_at` column adds `onupdate=func.now()`.
- Relationships use `lazy="noload"` by default. Load related data explicitly with `selectinload()` or `joinedload()`.

### Helper: `enum_values`

```python
# src/db/base.py
def enum_values(e: type[enum.Enum]) -> list[str]:
    """Extract string values from an Enum for PostgreSQL ENUM columns."""
    return [m.value for m in e]
```

Use this when declaring PostgreSQL `ENUM` columns:

```python
primary_type: Mapped[CreatureType] = mapped_column(
    postgresql.ENUM(CreatureType, name="creaturetype", create_type=False, values_callable=enum_values),
)
```

## AsyncSession lifecycle

`AsyncSessionMaker` is an async context manager that creates one session per `async with` block.

```python
# src/db/session.py
class AsyncSessionMaker:
    _engine = create_async_engine(
        url=settings.db.get_url().get_secret_value(),
        future=True,
        pool_pre_ping=True,
        pool_size=8,
        max_overflow=4,
        pool_timeout=10,
        pool_recycle=300,
    )
    _sessionmaker = async_sessionmaker(
        bind=_engine,
        autoflush=False,
        autocommit=False,
    )
```

Two critical settings:

- **`autoflush=False`** -- you must call `flush()` explicitly. No implicit SQL on queries.
- **`autocommit=False`** -- you must call `commit()` explicitly. Nothing persists until you do.

When the context manager exits normally, the session is closed. When an exception propagates, the session rolls back automatically.

## `flush()` vs `commit()`

| | `flush()` | `commit()` |
|---|-----------|------------|
| Sends SQL to DB | Yes | Yes |
| Assigns PKs / defaults | Yes | Yes |
| Makes changes permanent | No | Yes |
| Can be rolled back | Yes | No |
| Closes the transaction | No | Yes |
| Called by | Services, repositories | Router handler only |

`flush()` sends `INSERT`/`UPDATE`/`DELETE` statements to the database. The changes are visible within the same session but not yet committed. If anything fails later, the entire transaction rolls back.

`commit()` finalizes the transaction. After `commit()`, changes are permanent and visible to other sessions.

## Transaction boundaries

The core rule: **services never commit**. Each HTTP request gets one `AsyncSession`. Services call `flush()` to send SQL. The router handler calls `commit()` once after all work is done.

```python
# src/modules/characters/routers.py
@router.post("/me", status_code=status.HTTP_201_CREATED)
async def create_character(
    data: PlayerCharacterCreateDTO,
    user: FromDishka[User],
    session: FromDishka[AsyncSession],
) -> PlayerCharacterReadDTO:
    result = await services.create_character(session, user.id, data)
    await session.commit()
    return result
```

The service creates the character, grants starting currency, and flushes both operations. The router commits them atomically.

```python
# src/modules/characters/services.py (simplified)
async def create_character(session, user_id, data):
    character = PlayerCharacter(user_id=user_id, display_name=data.display_name)
    result = await character_repo.save(character)        # flush() inside

    await currency_credit(session, ...)                  # flush() inside
    await currency_credit(session, ...)                  # flush() inside

    return result                                        # no commit here
```

If `currency_credit` fails, the character creation is also rolled back. One transaction, one commit, all-or-nothing.

### Cross-module atomicity

Multiple services share the same session. The router orchestrates them:

```python
async with db_session_maker as session:
    char_service = PlayerCharacterService(session)
    currency_service = CurrencyService(session)

    character = await char_service.create(user_id, create_dto)
    await currency_service.credit(character.id, "GOLD", 500, "CHARACTER_CREATION")

    await session.commit()  # all or nothing
```

### BaseRepository

Repositories call `flush()` in `save()` and `delete()`. They never call `commit()`.

```python
# src/core/types/repositories.py
class BaseRepository[MT: SAModel, CDT: BaseDTO, RDT: BaseDTO]:
    async def save(self, data: MT | CDT) -> RDT:
        self._session.add(data)
        await self._session.flush()
        await self._session.refresh(data)
        return self._read_dto.model_validate(data)

    async def delete(self, instance: MT) -> None:
        await self._session.delete(instance)
        await self._session.flush()
```

## Savepoints

Use `session.begin_nested()` only when partial failure is acceptable. Most operations should use the outer transaction.

| Scenario | Use savepoint? | Reason |
|----------|---------------|--------|
| Create character + grant currency | No | Must be all-or-nothing |
| Quest completion + rewards | No | Must be atomic |
| Trade settlement | No | Both sides or neither |
| Auction batch settlement | **Yes** | One failure should not block others |
| Bulk NPC import | **Yes** | Skip invalid entries, process valid ones |

```python
async def settle_expired_auctions(self, batch_size: int = 100) -> int:
    listings = await self._repo.get_expired_active(limit=batch_size)
    settled_count = 0

    for listing in listings:
        async with self._session.begin_nested():
            try:
                await self._settle_single(listing)
                settled_count += 1
            except Exception:
                logger.exception(f"Failed to settle auction {listing.id}")
                continue

    return settled_count
```

Each auction settles in its own savepoint. A failure in one rolls back only that savepoint.

## JSONB vs normalized data

Use JSONB for data that is read as a blob and never filtered or joined on. Use normalized tables for everything else.

| Criteria | JSONB | Normalized table |
|----------|-------|-----------------|
| Read as a blob | Yes | -- |
| Variable schema | Yes | -- |
| Never in WHERE / JOIN | Yes | -- |
| Needs WHERE clause | -- | Yes |
| Needs UNIQUE constraint | -- | Yes |
| Needs FK reference | -- | Yes |
| Frequent partial updates | -- | Yes |

### JSONB examples from the codebase

```python
# src/modules/creature_species/models.py
egg_groups: Mapped[list[str]] = mapped_column(postgresql.JSONB, default=list, server_default="[]")

# src/modules/creature_species/models.py
effect_metadata: Mapped[dict[str, object] | None] = mapped_column(postgresql.JSONB)
```

`egg_groups` stores a list of breeding compatibility tags. Read once for breeding checks, never filtered in SQL. Good fit for JSONB.

`effect_metadata` holds arbitrary ability/move parameters. Read during battle calculations. No SQL filtering needed. Good fit for JSONB.

## Connection pool configuration

| Setting | Value | Rationale |
|---------|-------|-----------|
| `pool_size` | 8 | Matches typical web worker count |
| `max_overflow` | 4 | Handles spikes (up to 12 total connections) |
| `pool_timeout` | 10s | Fail fast if pool is exhausted |
| `pool_recycle` | 300s | Prevent stale connections from PG idle timeouts |
| `pool_pre_ping` | True | Verify connection health before checkout |

These values are set in `src/db/session.py` when creating the engine. The maximum number of concurrent database connections is `pool_size + max_overflow = 12`.

## Anti-patterns to avoid

### Committing inside a service

```python
# WRONG
class MyService:
    async def create(self, data):
        ...
        await self._session.commit()  # breaks transaction boundary
```

Services flush. Only the router commits.

### Multiple commits per request

```python
# WRONG
await service_a.do_work(session)
await session.commit()           # first commit
await service_b.do_work(session)
await session.commit()           # not atomic with the first
```

If `service_b` fails, `service_a` changes are already committed and cannot be rolled back.

### Sharing a session across requests

```python
# WRONG
app_session = AsyncSessionMaker()  # module-level session
```

Sessions are request-scoped. One request, one session.

### Unnecessary savepoints

```python
# WRONG
async with session.begin_nested():
    await service.create(data)  # the outer transaction handles this
```

Only use savepoints for batch operations with partial-failure tolerance.

### Holding a session during external I/O

```python
# WRONG
async with db_session_maker as session:
    data = await external_api.fetch()  # holds DB connection idle
    await service.process(session, data)
    await session.commit()

# RIGHT
data = await external_api.fetch()
async with db_session_maker as session:
    await service.process(session, data)
    await session.commit()
```

Fetch external data before opening the session. Every second spent waiting is a wasted connection pool slot.

## See also

- [Architecture: Database](../../../architecture/database.md) -- ER diagram, cascade strategy, index strategy, migration order
- [Architecture: Transactions & Sessions](../../../architecture/transactions-and-sessions.md) -- session lifecycle diagrams, WebSocket transaction patterns
