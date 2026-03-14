# Структура проекта

На этой странице описаны все директории и ключевые файлы репозитория. Используйте её как справочник при навигации по кодовой базе или добавлении новых модулей.

## Верхний уровень

```
tokemons-api/
├── main.py                 # ASGI entry point
├── pyproject.toml          # Зависимости, настройки инструментов
├── Makefile                # Команды fmt, lint, test, db
├── alembic.ini             # Конфигурация миграций Alembic
├── Dockerfile              # Образ для production
├── k8s/                    # Манифесты Kubernetes
├── migrations/             # Скрипты миграций Alembic
│   ├── env.py
│   └── versions/
├── scripts/                # Seed-данные, утилиты
├── src/                    # Исходный код приложения
├── tests/                  # Unit, integration, benchmark тесты
└── docs/
    ├── specs/              # Спецификации фич (15 модулей)
    └── architecture/       # Архитектурные решения, ADR
```

Точка входа -- файл из двух строк:

```python
# main.py
from src.core.asgi import get_app

app = get_app()
```

`get_app()` собирает полное FastAPI-приложение: middleware, обработчики ошибок, DI-контейнер, event bus и роутеры всех модулей.

## `src/core/` -- Инфраструктурный слой

```
src/core/
├── asgi.py                 # App factory, middleware stack, lifespan
├── di.py                   # Dishka DI интеграция (inject, DishkaRoute)
├── constants.py            # Игровые периоды времени (dawn/day/dusk/night)
├── exceptions.py           # Иерархия AppError
├── http.py                 # AsyncClient singleton
├── openapi.py              # Кастомная OpenAPI-схема с BearerAuth
├── swagger.py              # Swagger UI с кнопкой TON Connect
├── api/
│   └── routers.py          # v1_router, регистрация модулей, /v1/health
├── dependencies/
│   └── utils.py            # Валидация UUID/email
├── events/
│   ├── bus.py              # EventBus -- внутрипроцессный async pub/sub
│   ├── events.py           # Dataclass-события (CreatureCaptured, BattleCompleted, ...)
│   └── registry.py         # register_event_handlers() -- привязка обработчиков при старте
├── middleware/
│   ├── request_id.py       # Генерация X-Request-ID + привязка к loguru
│   └── rate_limit.py       # Rate limiter на скользящем окне (per-IP, per-account)
├── types/
│   ├── dto.py              # BaseDTO, PaginatedResponse[T]
│   ├── repositories.py     # BaseRepository[Model, CreateDTO, ReadDTO]
│   └── singleton.py        # Метакласс SingletonMeta
└── ws/
    ├── connection_manager.py   # Один WebSocket на персонажа
    ├── disconnect_manager.py   # Grace period перед forfeit боя
    ├── handler.py              # Логика endpoint /v1/ws/game
    ├── models.py               # WSMessage, WSResponse
    └── constants.py            # WS close codes (4001, 4003, ...)
```

### Ключевые подсистемы

**`asgi.py`** создаёт FastAPI-приложение, регистрирует middleware в порядке (RequestID -> RateLimit -> CORS), настраивает Sentry, монтирует event bus и запускает фоновые задачи через lifespan handler.

**`events/`** реализует внутрипроцессный event bus. Сервисы отправляют события; обработчики выполняются в той же транзакции:

```python
# src/core/events/bus.py
class EventBus:
    async def emit[E](self, event: E, session: AsyncSession) -> None:
        handlers = self._handlers.get(type(event), [])
        for handler in handlers:
            await handler(event, session)
```

**`types/`** содержит базовые классы, от которых наследуются все модули. `BaseDTO` настраивает `from_attributes=True` для маппинга из ORM. `BaseRepository` предоставляет `get_paginated()`, `save()`, `get_by_id_or_raise()` и `delete()`.

**`ws/`** управляет real-time коммуникацией. `ConnectionManager` хранит один WebSocket на персонажа. `DisconnectManager` даёт игроку время на переподключение перед forfeit боя.

## `src/db/` -- Слой базы данных

```
src/db/
├── base.py       # SAModel (DeclarativeBase + PostgreSQL naming conventions)
└── session.py    # AsyncSessionMaker (asyncpg engine + async_sessionmaker)
```

`SAModel` -- базовый класс для всех SQLAlchemy-моделей. Он задаёт соглашения именования для индексов, constraint и foreign key в PostgreSQL:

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

`AsyncSessionMaker` создаёт сессии БД. В роутерах используется как async context manager. Сервисы получают сессию, но никогда не вызывают `commit()` -- это делает роутер один раз после завершения всей работы.

## `src/modules/` -- Модули фич

Каждый модуль следует единой внутренней структуре:

```
src/modules/<name>/
├── __init__.py       # Экспортирует router
├── models.py         # SQLAlchemy-модели (наследуют SAModel)
├── dto.py            # Pydantic DTO (наследуют BaseDTO)
├── repositories.py   # Доступ к данным (наследуют BaseRepository)
├── services.py       # Бизнес-логика (или директория services/ для сложных модулей)
└── routers.py        # FastAPI endpoints (или директория routers/)
```

### Список модулей

| Модуль | Назначение |
|--------|------------|
| `auth` | Пользователи, роли, права, JWT-токены, TON/Telegram auth, RBAC |
| `characters` | Персонажи игроков, rebate-аккаунты |
| `creature_species` | Каталог видов, способности, типы, натуры, цепочки эволюций |
| `currency` | Валютные счета, транзакции, операции с балансом |
| `maps` | Игровые карты, порталы, коллизии тайлов |
| `items` | Шаблоны и определения предметов |
| `npcs` | Неигровые персонажи, деревья диалогов |
| `player_creatures` | Экземпляры существ, управление отрядом, приёмы, стартовые существа |
| `inventory` | Инвентарь игрока, использование и эффекты предметов |
| `wild_encounters` | Зоны спавна, механика столкновений, логика поимки |
| `battles` | Боевая система, калькулятор урона, разрешение ходов, WebSocket handler |
| `battle_challenges` | Жизненный цикл PvP-вызовов, задачи по истечению |
| `evolution` | Триггеры эволюции, пересчёт характеристик |
| `breeding` | Яйца, вылупление, on-chain breeding |
| `quests` | Шаблоны квестов, триггеры, ветвление, награды |
| `economy` | Магазины, обмен между игроками, аукционы |
| `bot` | Интеграция с Telegram-ботом, webhook, уведомления |

Сложные модули разбивают `services.py` на директорию. Например, `battles` содержит `battle_service.py`, `damage_calculator.py`, `turn_resolver.py` и `stat_stages.py`. Модули с WebSocket-взаимодействием имеют файл `ws_handler.py`.

## Tier-система

Модули организованы в 4 уровня зависимостей. Верхние уровни зависят от нижних. Зависимости никогда не идут вверх.

```
Tier 0 -- Foundational       auth, creature_species, maps, items
Tier 1 -- Character Layer     characters, currency, npcs
Tier 2 -- Game Objects        player_creatures, inventory, wild_encounters
Tier 3 -- Workflows           battles, battle_challenges, evolution,
                              breeding, quests, economy, bot
```

### Правила зависимостей

1. Модуль импортирует только из своего уровня или ниже.
2. Модули Tier 3 никогда не импортируют сервисы друг друга.
3. Сквозная функциональность использует event bus, а не прямые импорты.
4. Роутер -- это composition root: он инстанцирует сервисы из нескольких модулей.

### Таблица зависимостей

| Tier | Модуль | Зависит от |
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

## `tests/` -- Организация тестов

```
tests/
├── conftest.py         # Session-scoped БД, откат транзакций, api_client
├── factories/          # Factory-функции для тестовых данных (файл на модуль)
├── mimic/
│   ├── session.py      # FakeSessionMaker для unit-тестов
│   └── repo_helpers.py # Хелперы для тестирования репозиториев
├── unit/
│   ├── test_config.py  # Тесты валидации настроек
│   ├── core/           # Тесты EventBus, rate limiter, WS manager
│   └── modules/        # Тесты сервисов (директория на модуль)
├── integration/        # Полные HTTP-тесты через api_client (файл на модуль)
└── benchmark/          # Тесты производительности
```

**Unit-тесты** работают без базы данных. Они используют `FakeSessionMaker` и мок-репозитории. Каждый модуль имеет свою директорию в `tests/unit/modules/`.

**Integration-тесты** проходят через весь HTTP-стек с помощью `api_client`. Каждый тест выполняется внутри транзакции, которая откатывается после завершения. Файлы называются `test_<module>.py`.

**Factories** создают валидные экземпляры моделей для тестов. На каждый модуль -- свой файл (например, `tests/factories/characters.py`).

## Справочник ключевых файлов

| Файл | Назначение |
|------|------------|
| `main.py` | ASGI entry point: `app = get_app()` |
| `src/config.py` | Pydantic `BaseSettings`, env delimiter `__` |
| `src/core/asgi.py` | App factory, middleware, exception handlers, lifespan |
| `src/core/api/routers.py` | `v1_router`, регистрация модулей, `GET /v1/health` |
| `src/core/di.py` | Dishka DI: декоратор `inject()`, `DishkaRoute` |
| `src/core/exceptions.py` | `AppError`, `NotFoundError`, `ConflictError`, `ValidationError` |
| `src/core/types/dto.py` | `BaseDTO`, `PaginatedResponse[T]` |
| `src/core/types/repositories.py` | `BaseRepository[Model, CreateDTO, ReadDTO]` |
| `src/core/events/bus.py` | `EventBus` -- внутрипроцессный async event bus |
| `src/core/events/registry.py` | `register_event_handlers()` -- привязка при старте |
| `src/core/ws/handler.py` | Логика WebSocket endpoint `/v1/ws/game` |
| `src/db/base.py` | `SAModel` -- DeclarativeBase с PG naming |
| `src/db/session.py` | `AsyncSessionMaker` -- engine + session factory |
| `tests/conftest.py` | Фикстуры `session`, `api_client`, `test_app` |
| `tests/mimic/session.py` | `FakeSessionMaker` для unit-тестов |

## Смотрите также

- [Архитектура модулей](../../../architecture/modules.md) -- граф зависимостей, паттерны коммуникации, добавление новых модулей
- [Обзор системы](../../../architecture/overview.md) -- стек технологий, принципы проектирования, lifecycle запроса
- [Проектирование БД](../../../architecture/database.md) -- ER-диаграмма, индексы, миграции
