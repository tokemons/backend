# Tokemons API — Документация для разработчиков

Tokemons API — асинхронное FastAPI-приложение с 15+ модулями, ~156 REST-эндпоинтами, поддержкой WebSocket для боёв и обменов в реальном времени, внутрипроцессной шиной событий для межмодульного взаимодействия и dependency injection на базе Dishka. Эта документация охватывает всё, что нужно для понимания, расширения и отладки кодовой базы.

**[English version](../en/README.md)**

---

## Getting Started

- [Настройка локальной среды](getting-started/setup.md) — Установка зависимостей, настройка переменных окружения, запуск сервера и тестов.
- [Структура проекта](getting-started/project-structure.md) — Карта всех директорий и ключевых файлов репозитория.
- [Пошаговый разбор](getting-started/walkthrough.md) — Сквозной разбор фичи от запроса до ответа.

## Core Concepts

- [Request Lifecycle](core-concepts/request-lifecycle.md) — Цепочка middleware, получение сессии, делегирование в сервисы и правило единственного commit.
- [Module Pattern](core-concepts/module-pattern.md) — Пятислойная архитектура (models, DTOs, repositories, services, routers) и правила межмодульного взаимодействия.
- [Dependency Injection](core-concepts/dependency-injection.md) — Провайдеры Dishka, scopes, route-классы и подмена зависимостей в тестах.
- [Database](core-concepts/database.md) — Соглашения PostgreSQL, SQLAlchemy async, asyncpg, именование и паттерны транзакций.
- [Authentication и Authorization](core-concepts/auth.md) — Три auth-провайдера, JWT в HttpOnly cookies и модель прав доступа RBAC.
- [Error Handling](core-concepts/error-handling.md) — Иерархия AppError, формат JSON-ошибок и выброс исключений в сервисах.
- [Event System](core-concepts/event-system.md) — Развязанное межмодульное взаимодействие в рамках одной транзакции.
- [WebSocket Protocol](core-concepts/websocket.md) — Жизненный цикл соединения, формат сообщений, таймеры и реконнект для боёв и обменов.
- [Rate Limiting](core-concepts/rate-limiting.md) — Трёхуровневый sliding window rate limiter, обработка 429 и настройка лимитов через конфигурацию.
- [Configuration](core-concepts/configuration.md) — Pydantic BaseSettings, переменные окружения, тюнинг игрового баланса и значения по умолчанию.
- [Battle Engine](core-concepts/battle-engine.md) — Пошаговое разрешение PVP/PVE боёв, расчёт урона, погода, статусы, способности и предметы.
- [Creature System](core-concepts/creature-system.md) — Виды существ, существа игроков, расчёт характеристик, натуры, приёмы и отряды.
- [Evolution и Breeding](core-concepts/evolution-and-breeding.md) — Триггеры эволюции, правила разведения, вылупление яиц и наследование характеристик.
- [Game Economy](core-concepts/game-economy.md) — Две валюты, NPC-магазины, торговля между игроками, аукцион и append-only журнал аудита.
- [Bot Integration](core-concepts/bot-integration.md) — Telegram-бот на aiogram, обработка webhook, вызовы на бой, inline-карточки и уведомления.

## Guides

- [Создание модуля](guides/creating-module.md) — Пошаговое руководство по созданию нового модуля с нуля.
- [Написание тестов](guides/writing-tests.md) — Структура тестов, фикстуры, соглашения и паттерны для unit и integration тестов.
- [Добавление эндпоинтов](guides/adding-endpoints.md) — Добавление нового эндпоинта в существующий модуль, от DTO до route handler.
- [Миграции базы данных](guides/database-migrations.md) — Создание, применение, ревью и откат Alembic-миграций.

---

## Quick Links

- **Swagger UI** — `/docs` (доступен при запущенном сервере)
- **[Спецификации фич](../../specs/README.md)** — Полный индекс фич (15 модулей, 214 бизнес-правил, 156 эндпоинтов)
- **[Архитектура](../../architecture/README.md)** — Обзор системы, ADR, ER-диаграмма базы данных и принципы проектирования
