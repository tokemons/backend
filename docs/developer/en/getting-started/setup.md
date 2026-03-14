# Local Development Setup

Get the Tokemons API running on your machine in under 10 minutes. By the end you will have a working server, a seeded database, and passing tests.

## Prerequisites

| Tool       | Version   | Install                              |
|------------|-----------|--------------------------------------|
| Python     | >= 3.14   | [python.org](https://www.python.org) |
| uv         | latest    | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| PostgreSQL | >= 15     | `brew install postgresql@15` (macOS) or [postgresql.org](https://www.postgresql.org/download/) |

Make sure `psql` is on your `PATH` and the Postgres server is running before you continue.

## Installation

```bash
git clone git@github.com:<org>/tokemons-api.git
cd tokemons-api
uv sync --all-groups
```

`uv sync --all-groups` installs both runtime and dev dependencies defined in `pyproject.toml`. Always use `uv run` to execute project commands so that the correct virtualenv is activated automatically.

## Environment Variables

```bash
cp .env.example .env
```

The file `.env.example` ships with safe defaults for local development. Open `.env` and verify the database section matches your local Postgres:

| Variable        | Default    | Description                |
|-----------------|------------|----------------------------|
| `DB__HOST`      | `localhost`| Postgres host              |
| `DB__PORT`      | `5432`     | Postgres port              |
| `DB__USERNAME`  | `postgres` | Postgres user              |
| `DB__PASSWORD`  | `postgres` | Postgres password          |
| `DB__NAME`      | `pp_tokemons_api` | Database name       |
| `LOGGING_LEVEL` | `DEBUG`    | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `ENVIRONMENT`   | `development` | Deployment environment  |

Nested settings use `__` as a delimiter (defined in `src/config.py` via `env_nested_delimiter`). For example, `JWT__SECRET` maps to `settings.jwt.secret`.

Optional integrations (Sentry, Telegram bot, TON) work without configuration. Leave their values empty to skip them.

## Database Setup

Create the database and apply all migrations:

```bash
createdb pp_tokemons_api
uv run alembic upgrade head
```

`alembic upgrade head` runs every migration in `migrations/` sequentially. To seed the database with test data:

```bash
make seed
```

### Verify migrations are up to date

```bash
uv run alembic check
```

This command exits with an error if your models have diverged from the latest migration. It runs automatically as part of `make db`.

## Running the Server

```bash
uv run uvicorn main:app --host 0.0.0.0 --port 8000
```

The entry point is `main.py`, which calls `src/core/asgi.py:get_app()`.

## Verification

### Health check

```bash
curl http://localhost:8000/v1/health
```

Expected response:

```json
{"status": "healthy"}
```

The `/v1/health` endpoint executes `SELECT 1` against the database, so a successful response confirms both the server and the database connection.

### Swagger UI

Open [http://localhost:8000/docs](http://localhost:8000/docs) in your browser. You should see the interactive API documentation with all `/v1/` endpoints listed.

## Running Tests

```bash
# All tests (unit + integration)
uv run pytest

# Unit tests only
uv run pytest -k unit -v

# Integration tests only
uv run pytest -k integration -v

# Single module
uv run pytest tests/unit/modules/users/test_services.py -v

# Parallel execution (faster on multi-core machines)
uv run pytest -n auto
```

Tests automatically create a separate database (`test-pp_tokemons_api`), apply migrations, and wrap each test in a transaction that rolls back. No manual database setup is required for tests.

### Full CI pipeline locally

```bash
make ci
```

This runs formatting, linting, migration check, and parallel tests -- the same pipeline as CI.

### Individual make targets

| Command         | What it does                     |
|-----------------|----------------------------------|
| `make fmt`      | Format code with `ruff`          |
| `make lint`     | Run `ruff check` + `mypy`       |
| `make db`       | `alembic check` (migration drift)|
| `make test`     | `pytest` (sequential)            |
| `make test-xdist` | `pytest -n auto` (parallel)   |
| `make upgrade-db`| `alembic upgrade head`          |

## Troubleshooting

### `connection refused` on server start

Postgres is not running or `DB__HOST` / `DB__PORT` in `.env` are wrong. Verify with:

```bash
psql -h localhost -p 5432 -U postgres -c "SELECT 1"
```

### `FATAL: database "pp_tokemons_api" does not exist`

Create the database first:

```bash
createdb pp_tokemons_api
```

### `alembic check` fails after model changes

You have model changes that need a new migration:

```bash
uv run alembic revision --autogenerate -m "describe your change"
uv run alembic upgrade head
```

### `ModuleNotFoundError` when running commands

You are running Python outside the managed virtualenv. Prefix every command with `uv run`:

```bash
# Wrong
pytest
alembic upgrade head

# Correct
uv run pytest
uv run alembic upgrade head
```

### mypy errors in strict mode

The project enforces `strict = true` in `pyproject.toml`. All functions must have full type annotations. Check the mypy configuration in `pyproject.toml` under `[tool.mypy]` for the exact rules.

## See Also

- [Architecture Overview](../../../architecture/overview.md) -- system design, tech stack, request lifecycle
- [Database Schema](../../../architecture/database.md) -- ER diagram, indexes, migrations
- [Testing Strategy](../../../architecture/testing.md) -- fixture hierarchy, mock patterns, CI pipeline
