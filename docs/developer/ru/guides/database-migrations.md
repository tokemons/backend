# Миграции базы данных

Alembic управляет всеми изменениями схемы в Tokemons API. Каждое изменение базы данных -- новая таблица, новая колонка, переименование поля -- проходит через файл миграции. В этом руководстве описано создание, запуск, ревью и откат миграций.

## Создание миграции

```bash
uv run alembic revision --autogenerate -m "add_evolution_triggers_table"
```

Alembic сравнивает текущие SQLAlchemy-модели со схемой базы данных и генерирует функции `upgrade()` и `downgrade()`. Файл миграции появляется в `migrations/versions/`.

### Именование файлов

Шаблон из `alembic.ini` формирует имена файлов вида:

```
2026-03-10_6a253a0f30fd_add_evolution_triggers_table.py
```

Формат: `YYYY-MM-DD_<revision_hash>_<slug>.py`. Дата и hash генерируются автоматически. Slug берется из аргумента `-m`.

### Соглашения по именованию аргумента `-m`

| Действие | Пример |
|----------|--------|
| Новая таблица | `add_evolution_triggers_table` |
| Новая колонка | `add_display_name_and_avatar_url_to_users` |
| Переименование колонки | `rename_pokedex_number_to_tokedex_number` |
| Новый index | `add_index_on_species_primary_type` |
| Новый constraint | `add_unique_constraint_to_display_name` |
| Конвертация типа | `convert_varchar_to_enum_types` |
| Добавление значения enum | `add_completed_challenge_status` |

Начинайте с глагола (`add`, `rename`, `convert`, `drop`). Указывайте имя таблицы или колонки. Укладывайтесь в 60 символов.

## Запуск миграций

```bash
# Применить все ожидающие миграции
uv run alembic upgrade head

# Применить одну миграцию вперед
uv run alembic upgrade +1

# Откатить одну миграцию
uv run alembic downgrade -1

# Откатить до конкретной revision
uv run alembic downgrade 82d7591f5f67

# Проверить, что модели и БД синхронизированы (нет ожидающих миграций)
uv run alembic check
```

Команды `make` оборачивают эти вызовы:

```bash
make upgrade-db    # uv run alembic upgrade head
make db            # uv run alembic check
```

## Анатомия файла миграции

```python
# migrations/versions/2026-03-10_6a253a0f30fd_add_evolution_triggers_table.py

"""
add_evolution_triggers_table

Revision ID: 6a253a0f30fd
Revises: 1910f05dd064
Date: 2026-03-10 22:38:21.591951+00:00
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "6a253a0f30fd"
down_revision = "1910f05dd064"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evolution_triggers",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("from_species_id", sa.UUID(), nullable=False),
        sa.Column("to_species_id", sa.UUID(), nullable=False),
        # ... columns ...
        sa.PrimaryKeyConstraint("id", name=op.f("evolution_triggers_pkey")),
    )
    op.create_index(
        op.f("evolution_triggers_from_species_id_idx"),
        "evolution_triggers",
        ["from_species_id"],
    )


def downgrade() -> None:
    op.drop_index(op.f("evolution_triggers_from_species_id_idx"), table_name="evolution_triggers")
    op.drop_table("evolution_triggers")
```

Ключевые элементы:

- `revision` -- уникальный hash этой миграции.
- `down_revision` -- родительская миграция. Alembic использует это для построения цепочки.
- `upgrade()` -- применяет изменение.
- `downgrade()` -- отменяет изменение. Всегда проверяйте, что эта функция работает.

## Ревью автогенерированного кода

Alembic autogenerate -- это отправная точка, а не готовый результат. Всегда проверяйте сгенерированную миграцию перед запуском.

### Что autogenerate делает хорошо

- Новые таблицы и колонки
- Удаление таблиц и колонок
- Добавление/удаление indexes и constraints
- Изменения foreign keys
- Изменения типов колонок (в большинстве случаев)

### Что autogenerate пропускает

| Сценарий | Необходимое исправление |
|----------|------------------------|
| Создание PostgreSQL ENUM | Добавить `ENUM.create(op.get_bind(), checkfirst=True)` вручную |
| Удаление PostgreSQL ENUM | Добавить `ENUM.drop(op.get_bind(), checkfirst=True)` в `downgrade()` |
| Data migrations | Написать ручные `op.execute()` statements |
| Переименование колонок | Autogenerate определяет как drop + add; замените на `op.alter_column()` |
| Порядок колонок | Не значим в PostgreSQL, но проверяйте для читаемости |

### Работа с ENUM

Когда миграция создает PostgreSQL ENUM type, создавайте его явно перед таблицей:

```python
# migrations/versions/2026-03-10_6a253a0f30fd_add_evolution_triggers_table.py

def upgrade() -> None:
    evolutiontriggertype = postgresql.ENUM(
        "level", "item", "trade", "happiness", "time_of_day",
        name="evolutiontriggertype",
        create_type=False,
    )
    evolutiontriggertype.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "evolution_triggers",
        # ... columns using the enum ...
    )


def downgrade() -> None:
    op.drop_table("evolution_triggers")
    postgresql.ENUM(name="evolutiontriggertype").drop(op.get_bind(), checkfirst=True)
```

### Именование constraints

Все constraints следуют naming convention из `SAModel.metadata`:

| Тип | Паттерн | Пример |
|-----|---------|--------|
| Primary key | `<table>_pkey` | `evolution_triggers_pkey` |
| Foreign key | `<table>_<column>_fkey` | `evolution_triggers_from_species_id_fkey` |
| Unique | `<table>_<columns>_key` | `evolution_triggers_from_species_id_to_species_id_key` |
| Index | `<table>_<columns>_idx` | `evolution_triggers_from_species_id_idx` |
| Check | `<table>_<name>_check` | `currency_accounts_balance_check` |

Используйте `op.f("constraint_name")` для применения naming convention. Autogenerate делает это автоматически, но проверяйте в ручных миграциях.

## Порядок миграций

### Сначала таблицы-цели foreign keys

Если таблица B имеет foreign key на таблицу A, таблица A должна существовать первой. Создавайте миграции в порядке зависимостей.

```python
# ПРАВИЛЬНЫЙ порядок в одной миграции:
def upgrade() -> None:
    op.create_table("permissions", ...)   # нет FK-зависимостей
    op.create_table("roles", ...)         # нет FK-зависимостей
    op.create_table("users", ...)         # нет FK-зависимостей
    op.create_table("role_permissions", ...)  # FK на permissions, roles
    op.create_table("user_roles", ...)       # FK на users, roles
```

Функция `downgrade()` должна отменять в обратном порядке -- сначала удаляйте зависимые таблицы:

```python
def downgrade() -> None:
    op.drop_table("user_roles")           # зависит от users, roles
    op.drop_table("role_permissions")     # зависит от permissions, roles
    op.drop_table("users")
    op.drop_table("roles")
    op.drop_table("permissions")
```

### Зависимости между модулями

Если новая таблица ссылается на таблицу из другого модуля, миграция того модуля должна уже существовать в цепочке. Проверяйте `down_revision`, чтобы убедиться, что зависимость удовлетворена.

## Типовые сценарии

### Добавить колонку

```python
def upgrade() -> None:
    op.add_column("users", sa.Column("display_name", sa.String(50), nullable=True))

def downgrade() -> None:
    op.drop_column("users", "display_name")
```

### Добавить таблицу

```python
def upgrade() -> None:
    op.create_table(
        "player_creatures",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("owner_character_id", sa.UUID(), nullable=False),
        sa.Column("species_id", sa.UUID(), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_character_id"], ["player_characters.id"],
            name=op.f("player_creatures_owner_character_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("player_creatures_pkey")),
    )

def downgrade() -> None:
    op.drop_table("player_creatures")
```

### Добавить index

```python
def upgrade() -> None:
    op.create_index(
        op.f("player_creatures_owner_character_id_idx"),
        "player_creatures",
        ["owner_character_id"],
    )

def downgrade() -> None:
    op.drop_index(
        op.f("player_creatures_owner_character_id_idx"),
        table_name="player_creatures",
    )
```

### Переименовать колонку

```python
def upgrade() -> None:
    op.alter_column("creature_species", "pokedex_number", new_column_name="tokedex_number")

def downgrade() -> None:
    op.alter_column("creature_species", "tokedex_number", new_column_name="pokedex_number")
```

Autogenerate определяет это как drop + add. Всегда заменяйте на `alter_column`, чтобы сохранить данные.

### Добавить значение в PostgreSQL ENUM

```python
def upgrade() -> None:
    op.execute("ALTER TYPE challengestatus ADD VALUE IF NOT EXISTS 'completed'")

def downgrade() -> None:
    # PostgreSQL не поддерживает удаление значений enum.
    # Для отката нужно пересоздать enum type.
    pass
```

## Post-Write Hooks

Файл `alembic.ini` настраивает Black для автоматического форматирования файлов миграций:

```ini
[post_write_hooks]
hooks = black
black.type = console_scripts
black.entrypoint = black
black.options = -l 100 REVISION_SCRIPT_FILENAME
```

После `alembic revision` Black форматирует сгенерированный файл с длиной строки 100 символов.

## Конфигурация env

Файл `migrations/env.py` автоматически обнаруживает все модели:

```python
# migrations/env.py

def import_models(path: Path = Path("src/modules"), models_module_name: str = "models") -> None:
    """Recursively import all models from the modules directory."""
    for current_dir in path.rglob("*"):
        # ... discovers module/models.py and module/models/__init__.py ...
```

Это выполняется перед тем, как autogenerate сравнивает модели с базой данных. Вручную импортировать модели в файлах миграций не нужно.

## Тестирование миграций

Тестовый набор запускает все миграции со scope session перед выполнением любого теста:

```python
# tests/conftest.py

@pytest_asyncio.fixture(scope="session", loop_scope="session", autouse=True)
async def migrate_database(
    connection: AsyncConnection, alembic_config: alembic.config.Config
) -> None:
    await connection.run_sync(_upgrade_database, alembic_config)
    await connection.commit()
```

Запуск `make ci` проверяет, что все миграции применяются без ошибок на чистую тестовую БД.

## Правила безопасности

- **Никогда не применяйте миграции на production без явного разрешения.** Все DDL-изменения на production требуют ревью и согласования.
- Всегда тестируйте `upgrade()` и `downgrade()` локально перед push.
- Проверяйте автогенерированный код. Не применяйте вывод `alembic revision --autogenerate` вслепую.
- Запускайте `uv run alembic check` для проверки синхронизации моделей и базы данных.
- Делайте миграции маленькими и фокусированными. Одно логическое изменение на миграцию.

## Смотрите также

- [Database](../core-concepts/database.md) -- SAModel, naming conventions, жизненный цикл session
- [Architecture: Database](../../../architecture/database.md) -- ER-диаграмма, стратегия cascades, стратегия indexes
