# Database

Каждая модель, запрос и транзакция в Tokemons API работает через PostgreSQL, SQLAlchemy async и asyncpg. Эта страница описывает все соглашения и паттерны для работы со слоем базы данных.

## Stack

| Слой | Технология | Роль |
|------|-----------|------|
| RDBMS | PostgreSQL 15+ | Основное хранилище |
| ORM | SQLAlchemy 2.x (async) | Модели, запросы, управление сессиями |
| Driver | asyncpg | Асинхронный wire protocol для PostgreSQL |
| Migrations | Alembic | Версионирование схемы |

Строка подключения формируется из `DbSettings` в `src/config.py`:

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

Переопределяется через переменные окружения с разделителем `__`: `DB__HOST`, `DB__PORT`, `DB__NAME`, `DB__USERNAME`, `DB__PASSWORD`.

## SAModel

Все модели наследуются от `SAModel`. Он задаёт соглашения об именовании для PostgreSQL и автоматически маппит Python-типы на типы PostgreSQL.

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

`type_annotation_map` делает две вещи:

- Поля `datetime` всегда становятся колонками `DateTime(timezone=True)`. Никаких timezone-naive timestamps в базе.
- Поля `uuid.UUID` маппятся на нативный тип `UUID` в PostgreSQL.

### Именование constraints

| Тип | Паттерн | Пример |
|-----|---------|--------|
| Primary key | `<table>_pkey` | `player_creatures_pkey` |
| Foreign key | `<table>_<column>_fkey` | `player_creatures_species_id_fkey` |
| Unique | `<table>_<columns>_key` | `users_public_key_key` |
| Index | `<table>_<columns>_idx` | `player_creatures_owner_character_id_idx` |
| Check | `<table>_<name>_check` | `currency_accounts_balance_check` |

### Соглашения для моделей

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

Правила для каждой модели:

- Имена таблиц -- **множественное число**, **snake_case** (`player_creatures`, а не `PlayerCreature`).
- Каждая таблица имеет UUID `id` primary key с `default=uuid.uuid4`.
- Timestamp-колонки используют `server_default=func.now()`. Колонка `updated_at` добавляет `onupdate=func.now()`.
- Relationships используют `lazy="noload"` по умолчанию. Загружайте связанные данные явно через `selectinload()` или `joinedload()`.

### Helper: `enum_values`

```python
# src/db/base.py
def enum_values(e: type[enum.Enum]) -> list[str]:
    """Extract string values from an Enum for PostgreSQL ENUM columns."""
    return [m.value for m in e]
```

Используйте при объявлении PostgreSQL `ENUM` колонок:

```python
primary_type: Mapped[CreatureType] = mapped_column(
    postgresql.ENUM(CreatureType, name="creaturetype", create_type=False, values_callable=enum_values),
)
```

## AsyncSession lifecycle

`AsyncSessionMaker` -- async context manager, который создаёт одну сессию на блок `async with`.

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

Два критичных параметра:

- **`autoflush=False`** -- нужно вызывать `flush()` явно. Никакого неявного SQL при запросах.
- **`autocommit=False`** -- нужно вызывать `commit()` явно. Ничего не сохраняется, пока вы это не сделаете.

При нормальном выходе из context manager сессия закрывается. При исключении -- автоматический rollback.

## `flush()` vs `commit()`

| | `flush()` | `commit()` |
|---|-----------|------------|
| Отправляет SQL в БД | Да | Да |
| Назначает PK / defaults | Да | Да |
| Делает изменения постоянными | Нет | Да |
| Можно откатить | Да | Нет |
| Закрывает транзакцию | Нет | Да |
| Кто вызывает | Services, repositories | Только router handler |

`flush()` отправляет `INSERT`/`UPDATE`/`DELETE` в базу. Изменения видны внутри той же сессии, но ещё не закоммичены. Если что-то сломается позже, вся транзакция откатывается.

`commit()` завершает транзакцию. После `commit()` изменения постоянны и видны другим сессиям.

## Transaction boundaries

Ключевое правило: **services никогда не коммитят**. Каждый HTTP-запрос получает одну `AsyncSession`. Services вызывают `flush()` для отправки SQL. Router handler вызывает `commit()` один раз после всей работы.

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

Service создаёт персонажа, начисляет стартовую валюту и делает flush для обеих операций. Router коммитит их атомарно.

```python
# src/modules/characters/services.py (упрощённо)
async def create_character(session, user_id, data):
    character = PlayerCharacter(user_id=user_id, display_name=data.display_name)
    result = await character_repo.save(character)        # flush() внутри

    await currency_credit(session, ...)                  # flush() внутри
    await currency_credit(session, ...)                  # flush() внутри

    return result                                        # commit нет
```

Если `currency_credit` упадёт, создание персонажа тоже откатится. Одна транзакция, один commit, всё или ничего.

### Атомарность между модулями

Несколько services используют одну сессию. Router оркестрирует их:

```python
async with db_session_maker as session:
    char_service = PlayerCharacterService(session)
    currency_service = CurrencyService(session)

    character = await char_service.create(user_id, create_dto)
    await currency_service.credit(character.id, "GOLD", 500, "CHARACTER_CREATION")

    await session.commit()  # всё или ничего
```

### BaseRepository

Repositories вызывают `flush()` в `save()` и `delete()`. Они никогда не вызывают `commit()`.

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

Используйте `session.begin_nested()` только когда допустим частичный отказ. Большинство операций должны использовать внешнюю транзакцию.

| Сценарий | Savepoint? | Причина |
|----------|-----------|---------|
| Создание персонажа + начисление валюты | Нет | Должно быть атомарным |
| Завершение квеста + награды | Нет | Должно быть атомарным |
| Расчёт торговой сделки | Нет | Обе стороны или ни одна |
| Batch-расчёт аукционов | **Да** | Один сбой не должен блокировать остальные |
| Массовый импорт NPC | **Да** | Пропускать невалидные, обрабатывать валидные |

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

Каждый аукцион рассчитывается в своём savepoint. Сбой одного откатывает только этот savepoint.

## JSONB vs normalized data

Используйте JSONB для данных, которые читаются целиком и никогда не фильтруются и не участвуют в JOIN. Для всего остального -- нормализованные таблицы.

| Критерий | JSONB | Нормализованная таблица |
|----------|-------|------------------------|
| Читается как blob | Да | -- |
| Переменная схема | Да | -- |
| Никогда в WHERE / JOIN | Да | -- |
| Нужен WHERE | -- | Да |
| Нужен UNIQUE constraint | -- | Да |
| Нужна FK-ссылка | -- | Да |
| Частые partial updates | -- | Да |

### Примеры JSONB из кодовой базы

```python
# src/modules/creature_species/models.py
egg_groups: Mapped[list[str]] = mapped_column(postgresql.JSONB, default=list, server_default="[]")

# src/modules/creature_species/models.py
effect_metadata: Mapped[dict[str, object] | None] = mapped_column(postgresql.JSONB)
```

`egg_groups` хранит список тегов совместимости для разведения. Читается один раз при проверке, никогда не фильтруется в SQL. Хорошо подходит для JSONB.

`effect_metadata` содержит произвольные параметры способностей и атак. Читается при расчётах в бою. SQL-фильтрация не нужна. Хорошо подходит для JSONB.

## Connection pool configuration

| Параметр | Значение | Обоснование |
|----------|----------|-------------|
| `pool_size` | 8 | Соответствует типичному числу web workers |
| `max_overflow` | 4 | Обработка пиков (до 12 соединений) |
| `pool_timeout` | 10s | Быстрый отказ при исчерпании пула |
| `pool_recycle` | 300s | Предотвращение устаревших соединений от PG idle timeouts |
| `pool_pre_ping` | True | Проверка работоспособности соединения перед выдачей |

Эти значения задаются в `src/db/session.py` при создании engine. Максимальное число одновременных подключений к базе -- `pool_size + max_overflow = 12`.

## Anti-patterns

### Commit внутри service

```python
# НЕПРАВИЛЬНО
class MyService:
    async def create(self, data):
        ...
        await self._session.commit()  # ломает границу транзакции
```

Services делают flush. Коммитит только router.

### Несколько commits за один запрос

```python
# НЕПРАВИЛЬНО
await service_a.do_work(session)
await session.commit()           # первый commit
await service_b.do_work(session)
await session.commit()           # не атомарен с первым
```

Если `service_b` упадёт, изменения `service_a` уже закоммичены и не откатятся.

### Разделение сессии между запросами

```python
# НЕПРАВИЛЬНО
app_session = AsyncSessionMaker()  # module-level сессия
```

Сессии привязаны к запросу. Один запрос -- одна сессия.

### Лишние savepoints

```python
# НЕПРАВИЛЬНО
async with session.begin_nested():
    await service.create(data)  # внешняя транзакция справится сама
```

Используйте savepoints только для batch-операций с допустимым частичным отказом.

### Удержание сессии во время внешнего I/O

```python
# НЕПРАВИЛЬНО
async with db_session_maker as session:
    data = await external_api.fetch()  # держит соединение с БД без дела
    await service.process(session, data)
    await session.commit()

# ПРАВИЛЬНО
data = await external_api.fetch()
async with db_session_maker as session:
    await service.process(session, data)
    await session.commit()
```

Получайте внешние данные до открытия сессии. Каждая секунда ожидания -- впустую потраченный слот connection pool.

## See also

- [Architecture: Database](../../../architecture/database.md) -- ER-диаграмма, стратегия cascades, стратегия индексов, порядок миграций
- [Architecture: Transactions & Sessions](../../../architecture/transactions-and-sessions.md) -- диаграммы lifecycle сессий, паттерны транзакций для WebSocket
