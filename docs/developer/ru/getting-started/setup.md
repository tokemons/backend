# Настройка локального окружения

Запуск Tokemons API на локальной машине займет не больше 10 минут. В результате у вас будет работающий сервер, база данных с тестовыми данными и проходящие тесты.

## Необходимые инструменты

| Инструмент | Версия    | Установка                            |
|------------|-----------|--------------------------------------|
| Python     | >= 3.14   | [python.org](https://www.python.org) |
| uv         | latest    | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| PostgreSQL | >= 15     | `brew install postgresql@15` (macOS) или [postgresql.org](https://www.postgresql.org/download/) |

Убедитесь, что `psql` доступен в `PATH` и сервер Postgres запущен.

## Установка

```bash
git clone git@github.com:<org>/tokemons-api.git
cd tokemons-api
uv sync --all-groups
```

`uv sync --all-groups` устанавливает runtime- и dev-зависимости из `pyproject.toml`. Все команды проекта запускаются через `uv run` -- это гарантирует использование правильного virtualenv.

## Переменные окружения

```bash
cp .env.example .env
```

Файл `.env.example` содержит безопасные значения для локальной разработки. Откройте `.env` и проверьте, что секция базы данных соответствует вашему локальному Postgres:

| Переменная      | По умолчанию | Описание                   |
|-----------------|--------------|----------------------------|
| `DB__HOST`      | `localhost`  | Хост Postgres              |
| `DB__PORT`      | `5432`       | Порт Postgres              |
| `DB__USERNAME`  | `postgres`   | Пользователь Postgres      |
| `DB__PASSWORD`  | `postgres`   | Пароль Postgres            |
| `DB__NAME`      | `pp_tokemons_api` | Имя базы данных       |
| `LOGGING_LEVEL` | `DEBUG`      | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `ENVIRONMENT`   | `development`| Среда развертывания        |

Вложенные настройки используют `__` как разделитель (задано в `src/config.py` через `env_nested_delimiter`). Например, `JWT__SECRET` соответствует `settings.jwt.secret`.

Опциональные интеграции (Sentry, Telegram bot, TON) работают без конфигурации. Оставьте их значения пустыми, чтобы пропустить.

## Настройка базы данных

Создайте базу данных и примените все миграции:

```bash
createdb pp_tokemons_api
uv run alembic upgrade head
```

`alembic upgrade head` последовательно применяет все миграции из `migrations/`. Для заполнения базы тестовыми данными:

```bash
make seed
```

### Проверка актуальности миграций

```bash
uv run alembic check
```

Команда завершится с ошибкой, если модели разошлись с последней миграцией. Запускается автоматически как часть `make db`.

## Запуск сервера

```bash
uv run uvicorn main:app --host 0.0.0.0 --port 8000
```

Точка входа -- `main.py`, который вызывает `src/core/asgi.py:get_app()`.

## Проверка работоспособности

### Health check

```bash
curl http://localhost:8000/v1/health
```

Ожидаемый ответ:

```json
{"status": "healthy"}
```

Endpoint `/v1/health` выполняет `SELECT 1` к базе данных. Успешный ответ подтверждает работу и сервера, и подключения к базе.

### Swagger UI

Откройте [http://localhost:8000/docs](http://localhost:8000/docs) в браузере. Вы увидите интерактивную документацию API со всеми endpoint под `/v1/`.

## Запуск тестов

```bash
# Все тесты (unit + integration)
uv run pytest

# Только unit-тесты
uv run pytest -k unit -v

# Только integration-тесты
uv run pytest -k integration -v

# Отдельный модуль
uv run pytest tests/unit/modules/users/test_services.py -v

# Параллельный запуск (быстрее на многоядерных машинах)
uv run pytest -n auto
```

Тесты автоматически создают отдельную базу (`test-pp_tokemons_api`), применяют миграции и оборачивают каждый тест в транзакцию с rollback. Ручная настройка базы для тестов не нужна.

### Полный CI pipeline локально

```bash
make ci
```

Запускает форматирование, линтинг, проверку миграций и параллельные тесты -- то же, что выполняется в CI.

### Отдельные make-команды

| Команда           | Что делает                              |
|-------------------|-----------------------------------------|
| `make fmt`        | Форматирование кода через `ruff`        |
| `make lint`       | `ruff check` + `mypy`                   |
| `make db`         | `alembic check` (дрифт миграций)        |
| `make test`       | `pytest` (последовательно)              |
| `make test-xdist` | `pytest -n auto` (параллельно)          |
| `make upgrade-db` | `alembic upgrade head`                  |

## Решение проблем

### `connection refused` при запуске сервера

Postgres не запущен или `DB__HOST` / `DB__PORT` в `.env` указаны неверно. Проверьте подключение:

```bash
psql -h localhost -p 5432 -U postgres -c "SELECT 1"
```

### `FATAL: database "pp_tokemons_api" does not exist`

Сначала создайте базу данных:

```bash
createdb pp_tokemons_api
```

### `alembic check` падает после изменения моделей

Есть изменения в моделях, для которых нужна новая миграция:

```bash
uv run alembic revision --autogenerate -m "describe your change"
uv run alembic upgrade head
```

### `ModuleNotFoundError` при запуске команд

Python запущен вне managed virtualenv. Добавляйте `uv run` перед каждой командой:

```bash
# Неправильно
pytest
alembic upgrade head

# Правильно
uv run pytest
uv run alembic upgrade head
```

### Ошибки mypy в strict mode

Проект использует `strict = true` в `pyproject.toml`. Все функции должны иметь полные type annotations. Настройки mypy находятся в `pyproject.toml` в секции `[tool.mypy]`.

## Смотрите также

- [Архитектура проекта](../../../architecture/overview.md) -- дизайн системы, tech stack, жизненный цикл запроса
- [Схема базы данных](../../../architecture/database.md) -- ER-диаграмма, индексы, миграции
- [Стратегия тестирования](../../../architecture/testing.md) -- иерархия fixture, mock-паттерны, CI pipeline
