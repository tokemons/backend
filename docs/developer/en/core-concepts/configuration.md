# Configuration

The Tokemons API uses Pydantic `BaseSettings` for all configuration. Every game-balance number, infrastructure setting, and secret is managed through environment variables with sensible defaults.

## How It Works

```python
# src/config.py
from pydantic import BaseModel, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Config(BaseSettings):
    logging_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    environment: str = "development"

    db: DbSettings = DbSettings()
    jwt: JWTSettings = JWTSettings()
    economy: EconomySettings = EconomySettings()
    game: GameSettings = GameSettings()
    # ... other sections

    model_config = SettingsConfigDict(
        env_nested_delimiter="__",
        extra="ignore",
    )

settings = Config()
```

The `Config` class reads from `.env` and environment variables on import. Nested settings use `__` as a delimiter. For example, `DB__HOST=myhost` maps to `settings.db.host`.

Access configuration anywhere via the singleton:

```python
from src.config import settings

url = settings.db.get_url()
ttl = settings.jwt.access_token_ttl_minutes
```

## Config Sections

Each section is a `BaseModel` subclass with typed fields and defaults.

| Section | Class | Purpose |
|---------|-------|---------|
| `db` | `DbSettings` | PostgreSQL connection |
| `sentry` | `SentrySettings` | Error tracking |
| `cors` | `CORSSettings` | Cross-origin resource sharing |
| `rate_limit` | `RateLimitSettings` | Per-IP and per-account throttling |
| `jwt` | `JWTSettings` | Token signing and cookie policy |
| `ton` | `TonSettings` | TON blockchain integration |
| `telegram` | `TelegramSettings` | Telegram bot and OAuth |
| `economy` | `EconomySettings` | Gold/tokecoin costs and rewards |
| `game` | `GameSettings` | Battle, breeding, tournament rules |
| `sprites` | `SpriteSettings` | CDN URLs for creature sprites |

## Essential Env Vars for Development

Copy the example file and adjust database credentials:

```bash
cp .env.example .env
```

These variables are enough to run the server locally:

| Variable | Default | Description |
|----------|---------|-------------|
| `LOGGING_LEVEL` | `DEBUG` | Log verbosity |
| `ENVIRONMENT` | `development` | Deployment environment |
| `DB__HOST` | `localhost` | PostgreSQL host |
| `DB__PORT` | `5432` | PostgreSQL port |
| `DB__USERNAME` | `postgres` | Database user |
| `DB__PASSWORD` | `postgres` | Database password |
| `DB__NAME` | `pp_tokemons_api` | Database name |

Optional integrations (Sentry, Telegram, TON) work without configuration. Leave their values empty to skip them.

### Secrets

Fields typed as `SecretStr` never appear in logs or serialized output:

```python
class JWTSettings(BaseModel):
    secret: SecretStr = SecretStr("dev-secret-change-in-production!")

class DbSettings(BaseModel):
    password: SecretStr = SecretStr("postgres")
```

The dev defaults are safe for local work. Override `JWT__SECRET` and `DB__PASSWORD` in production.

## Nested Delimiter `__`

The delimiter `__` maps flat env vars to nested Python attributes:

| Env Variable | Python Path | Value |
|-------------|-------------|-------|
| `DB__HOST` | `settings.db.host` | `"localhost"` |
| `JWT__ACCESS_TOKEN_TTL_MINUTES` | `settings.jwt.access_token_ttl_minutes` | `30` |
| `ECONOMY__COST__BREEDING_BASE` | `settings.economy.cost.breeding_base` | `100` |
| `GAME__MAX_PARTY_SIZE` | `settings.game.max_party_size` | `6` |

Three levels deep is the maximum nesting (e.g., `ECONOMY__COST__BREEDING_BASE`). The `extra="ignore"` option prevents unknown env vars from crashing the app.

## Adding a New Config Section

Follow these three steps in `src/config.py`.

### Step 1: Define the settings model

```python
class MyFeatureSettings(BaseModel):
    enabled: bool = True
    timeout_seconds: int = 30
    api_key: SecretStr = SecretStr("")
```

Use `BaseModel`, not `BaseSettings`. Only the root `Config` class extends `BaseSettings`.

### Step 2: Register it in `Config`

```python
class Config(BaseSettings):
    # ... existing sections
    my_feature: MyFeatureSettings = MyFeatureSettings()
```

Always provide a default instance so the app starts without extra env vars.

### Step 3: Set env vars and use in code

```bash
# .env
MY_FEATURE__ENABLED=false
MY_FEATURE__TIMEOUT_SECONDS=60
MY_FEATURE__API_KEY=secret-key
```

```python
from src.config import settings

if settings.my_feature.enabled:
    call_api(timeout=settings.my_feature.timeout_seconds)
```

## Game Balance Tuning

All balance-affecting values live in `EconomySettings` and `GameSettings`. No game number is hardcoded. Tune any value by setting an env var -- no code changes needed.

### Economy Costs

| Operation | Env Variable | Default | Formula |
|-----------|-------------|---------|---------|
| Breeding | `ECONOMY__COST__BREEDING_BASE` | `100` | `base * 2^(rarity_sum - 2)` |
| Evolution | `ECONOMY__COST__EVOLUTION_BASE` | `50` | `base * stage` |
| Tournament entry | `ECONOMY__COST__TOURNAMENT_ENTRY` | `100` | flat |
| Crafting (common) | `ECONOMY__COST__CRAFT_COMMON` | `10` | flat |
| Crafting (legendary) | `ECONOMY__COST__CRAFT_LEGENDARY` | `250` | flat |
| Marketplace fee | `ECONOMY__COST__MARKETPLACE_FEE_PERCENT` | `5` | `price * fee / 100` |
| Move relearn | `ECONOMY__COST__MOVE_RELEARN` | `20` | flat |
| Name change | `ECONOMY__COST__NAME_CHANGE` | `50` | flat |

### Economy Rewards

| Source | Env Variable | Default |
|--------|-------------|---------|
| PVP victory | `ECONOMY__REWARD__PVP_VICTORY` | `10` |
| PVE completion | `ECONOMY__REWARD__PVE_COMPLETION` | `5` |
| Quest | `ECONOMY__REWARD__QUEST_REWARD` | `20` |
| Daily challenge | `ECONOMY__REWARD__DAILY_CHALLENGE` | `15` |
| Weekly challenge | `ECONOMY__REWARD__WEEKLY_CHALLENGE` | `100` |
| Tournament 1st | `ECONOMY__REWARD__TOURNAMENT_1ST` | `500` |
| Tournament 2nd | `ECONOMY__REWARD__TOURNAMENT_2ND` | `250` |
| Tournament 3rd | `ECONOMY__REWARD__TOURNAMENT_3RD` | `125` |

### Battle Mechanics

| Mechanic | Env Variable | Default |
|----------|-------------|---------|
| Critical hit base rate | `GAME__CRITICAL_HIT_BASE_RATE` | `0.0417` (1/24) |
| Critical hit high rate | `GAME__CRITICAL_HIT_HIGH_RATE` | `0.125` (1/8) |
| Critical hit multiplier | `GAME__CRITICAL_HIT_MULTIPLIER` | `1.5` |
| STAB bonus | `GAME__STAB_MULTIPLIER` | `1.5` |
| Weather duration | `GAME__WEATHER_DURATION_TURNS` | `5` turns |

### Creature Limits

| Mechanic | Env Variable | Default |
|----------|-------------|---------|
| Max party size | `GAME__MAX_PARTY_SIZE` | `6` |
| Max move slots | `GAME__MAX_MOVE_SLOTS` | `4` |
| Max IV value | `GAME__MAX_IV_VALUE` | `31` |
| Max EV per stat | `GAME__MAX_EV_PER_STAT` | `252` |
| Max EV total | `GAME__MAX_EV_TOTAL` | `510` |
| Shiny rate | `GAME__SHINY_RATE_BASE` | `4096` (1/4096) |
| Max breed count | `GAME__MAX_BREED_COUNT` | `7` |

### Rate Limiting

Rate limits use a per-IP and per-account bucket system with endpoint-specific overrides:

| Bucket | Env Variable | Default |
|--------|-------------|---------|
| IP global | `RATE_LIMIT__IP__LIMIT` | `300` req/min |
| Account global | `RATE_LIMIT__ACCOUNT__LIMIT` | `200` req/min |
| Auth endpoints | endpoint rule | `10` req/min |
| Battle endpoints | endpoint rule | `20` req/min |

Disable rate limiting entirely for local development:

```bash
RATE_LIMIT__ENABLED=false
```

## See Also

- [Full Environment Variables Reference](../../../architecture/configuration.md) -- complete table of every env var, default, and description
- [Local Development Setup](../getting-started/setup.md) -- getting the server running
- [Architecture Overview](../../../architecture/overview.md) -- system design and request lifecycle
