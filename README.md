# Tokemons API

[![CI](https://github.com/ruslan-korneev/tokemons-api/actions/workflows/ci.yml/badge.svg)](https://github.com/ruslan-korneev/tokemons-api/actions/workflows/ci.yml)
[![codecov](https://codecov.io/gh/ruslan-korneev/tokemons-api/graph/badge.svg?token=FzVH95pZcs)](https://codecov.io/gh/ruslan-korneev/tokemons-api)

[![Python 3.14+](https://img.shields.io/badge/python-3.14+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.135-009688.svg?logo=fastapi)](https://fastapi.tiangolo.com)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![mypy](https://img.shields.io/badge/mypy-strict-blue.svg)](http://mypy-lang.org/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-yellow.svg)](https://opensource.org/licenses/Apache-2.0)

Backend for a [Tokemons](https://tokemons.fi) game built with FastAPI, SQLAlchemy 2.0 (async), and PostgreSQL.

## Tech Stack

Python 3.14 · FastAPI · SQLAlchemy 2.0 · PostgreSQL 17 · Alembic · dishka (DI) · uv

## Prerequisites

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)
- PostgreSQL 17+

## Quick Start

```bash
cp .env.example .env          # configure environment
uv sync --all-groups          # install dependencies
uv run alembic upgrade head   # apply migrations
uv run uvicorn main:app --host 0.0.0.0 --port 8000
```

## Configuration

Copy `.env.example` to `.env` and fill in the values. Env vars use `__` as nested delimiter (e.g. `DB__HOST`).

**Required:**

| Variable | Description |
|----------|-------------|
| `DB__HOST`, `DB__PORT`, `DB__NAME`, `DB__USERNAME`, `DB__PASSWORD` | PostgreSQL connection. Defaults work for local `postgres:postgres` on port 5432 |
| `JWT__SECRET` | Secret key for signing JWT tokens. **Generate a strong random string for production** (`openssl rand -hex 32`) |

**Auth providers** (needed for login to work):

| Variable | Description | Where to get |
|----------|-------------|--------------|
| `TELEGRAM__BOT_TOKEN` | Telegram Bot API token | [@BotFather](https://t.me/BotFather) — create a bot, copy the token |
| `TELEGRAM__OAUTH_CLIENT_SECRET` | Secret for Telegram OAuth flow | Same bot settings or your OAuth provider config |
| `TELEGRAM__OAUTH_ALLOWED_HOSTS` | Allowed redirect hosts for OAuth | Your frontend domain(s) |
| `TON__ALLOWED_DOMAINS` | Domains allowed for TON Connect proof verification | Your frontend domain(s) |
| `TON__NETWORK` | `mainnet` or `testnet` | Depends on your TON environment |

**Optional:**

| Variable | Description |
|----------|-------------|
| `SENTRY__DSN` | Sentry DSN for error tracking. Leave empty to disable |
| `CORS__ALLOW_ORIGINS` | Allowed CORS origins (default: `["*"]`) |
| `RATE_LIMIT__ENABLED` | Enable rate limiting (default: `true`) |
| `SPRITES__BASE_URL` | Base URL for creature sprite assets |
| `SWAGGER_TONCONNECT_MANIFEST_URL` | TonConnect manifest URL for Swagger UI |
| `SWAGGER_TELEGRAM_OAUTH_ENABLED` | Enable Telegram OAuth button in Swagger |
| `ENVIRONMENT` | `development` / `production` (default: `development`) |
| `LOGGING_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` (default: `INFO`) |

Game balance settings (`ECONOMY__*`, `GAME__*`) have sensible defaults — see [`src/config.py`](src/config.py) for the full list.

## Development

```bash
make          # fmt + lint + db check + test
make ci       # full CI pipeline
make fmt      # format code
make lint     # ruff + mypy
make test     # run tests
make db       # check migrations
```

## Docs

Architecture and specs are in [`docs/`](docs/) — includes C4 diagrams, 17 ADRs, and feature specifications for 15 modules.
