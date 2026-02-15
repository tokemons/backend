# Configuration

All configuration uses Pydantic `BaseSettings` with nested models. Environment variables use `__` as the nested delimiter. Every game-balance number is configurable via env vars with sensible defaults.

## Config Class Hierarchy

```mermaid
classDiagram
    class Config {
        +Path root_dir
        +str logging_level
        +str environment
        +str project_title
        +DbSettings db
        +SentrySettings sentry
        +CORSSettings cors
        +RateLimitSettings rate_limit
        +JWTSettings jwt
        +TonSettings ton
        +TelegramSettings telegram
        +EconomySettings economy
        +GameSettings game
        +SpriteSettings sprites
    }

    class DbSettings {
        +str host
        +int port
        +str name
        +str username
        +SecretStr password
        +get_url() SecretStr
    }

    class SentrySettings {
        +SecretStr dsn
        +bool enable_tracing
        +float traces_sample_rate
        +float profiles_sample_rate
    }

    class CORSSettings {
        +list allow_origins
        +str allow_origin_regex
        +bool allow_credentials
        +list allow_methods
        +list allow_headers
        +int max_age
    }

    class RateLimitSettings {
        +bool enabled
        +int requests_per_minute
        +int burst_size
    }

    class JWTSettings {
        +SecretStr secret
        +str algorithm
        +int access_token_ttl_minutes
        +int refresh_token_ttl_days
        +bool cookie_secure
        +str cookie_samesite
    }

    class TonSettings {
        +str network
        +list allowed_domains
        +int proof_ttl_seconds
        +int base_breeding_fee_nanoton
    }

    class TelegramSettings {
        +SecretStr bot_token
        +int auth_ttl_seconds
    }

    class EconomySettings {
        +int starting_gold
        +int starting_tokecoin
        +EconomyCostSettings cost
        +EconomyRewardSettings reward
    }

    class GameSettings {
        +int max_party_size
        +int max_move_slots
        +float critical_hit_multiplier
        +int auction_max_duration_hours
        +int tournament_max_participants
    }

    Config --> DbSettings
    Config --> SentrySettings
    Config --> CORSSettings
    Config --> RateLimitSettings
    Config --> JWTSettings
    Config --> TonSettings
    Config --> TelegramSettings
    Config --> EconomySettings
    Config --> GameSettings
```

## Current Implementation

The existing `Config` class in `src/config.py`:

```python
class Config(BaseSettings):
    root_dir: Path = Path(__file__).parent.parent.resolve()
    logging_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    environment: str = "development"
    project_title: str = "Tokemons API"
    project_description: str = "Tokemons API"

    db: DbSettings = DbSettings()
    sentry: SentrySettings = SentrySettings()
    cors: CORSSettings = CORSSettings()
    rate_limit: RateLimitSettings = RateLimitSettings()

    model_config = SettingsConfigDict(
        env_nested_delimiter="__",
        extra="ignore",
    )
```

Sections below (`jwt`, `ton`, `telegram`, `economy`, `game`, `sprites`) should be added to `Config` as modules are implemented.

## Full Environment Variables Reference

### Infrastructure

| Setting | Env Variable | Type | Default | Description |
|---------|-------------|------|---------|-------------|
| Logging level | `LOGGING_LEVEL` | str | `INFO` | Loguru log level |
| Environment | `ENVIRONMENT` | str | `development` | deployment environment name |
| DB host | `DB__HOST` | str | `localhost` | PostgreSQL host |
| DB port | `DB__PORT` | int | `5432` | PostgreSQL port |
| DB name | `DB__NAME` | str | `postgres` | Database name |
| DB username | `DB__USERNAME` | str | `postgres` | Database user |
| DB password | `DB__PASSWORD` | SecretStr | `postgres` | Database password |
| Sentry DSN | `SENTRY__DSN` | SecretStr | `""` | Sentry error tracking DSN (empty = disabled) |
| Sentry tracing | `SENTRY__ENABLE_TRACING` | bool | `true` | Enable Sentry performance tracing |
| Sentry traces rate | `SENTRY__TRACES_SAMPLE_RATE` | float | `1.0` | Traces sample rate (0.0-1.0) |
| CORS origins | `CORS__ALLOW_ORIGINS` | list | `["*"]` | Allowed CORS origins |
| CORS credentials | `CORS__ALLOW_CREDENTIALS` | bool | `true` | Allow credentials in CORS |
| CORS max age | `CORS__MAX_AGE` | int | `600` | Preflight cache duration (seconds) |
| Rate limit enabled | `RATE_LIMIT__ENABLED` | bool | `true` | Enable rate limiting middleware |
| Rate limit RPM | `RATE_LIMIT__REQUESTS_PER_MINUTE` | int | `60` | Requests per minute per IP |
| Rate limit burst | `RATE_LIMIT__BURST_SIZE` | int | `10` | Token bucket burst size |

### Auth

| Setting | Env Variable | Type | Default | Description |
|---------|-------------|------|---------|-------------|
| JWT secret | `JWT__SECRET` | SecretStr | — | JWT signing secret (must set in production) |
| JWT algorithm | `JWT__ALGORITHM` | str | `HS256` | JWT signing algorithm |
| Access token TTL | `JWT__ACCESS_TOKEN_TTL_MINUTES` | int | `30` | Access token lifetime (minutes) |
| Refresh token TTL | `JWT__REFRESH_TOKEN_TTL_DAYS` | int | `7` | Refresh token lifetime (days) |
| Cookie secure | `JWT__COOKIE_SECURE` | bool | `true` | HTTPS-only cookies |
| Cookie SameSite | `JWT__COOKIE_SAMESITE` | str | `lax` | SameSite cookie policy |
| TON network | `TON__NETWORK` | str | `mainnet` | TON network (mainnet/testnet) |
| TON domains | `TON__ALLOWED_DOMAINS` | list | `[]` | Allowed TON Connect domains |
| TON proof TTL | `TON__PROOF_TTL_SECONDS` | int | `300` | TON proof payload expiration |
| TON breeding fee | `TON__BASE_BREEDING_FEE_NANOTON` | int | `500000000` | Base on-chain breeding fee (0.5 TON) |
| Telegram bot token | `TELEGRAM__BOT_TOKEN` | SecretStr | `""` | Telegram bot token for auth verification |
| Telegram auth TTL | `TELEGRAM__AUTH_TTL_SECONDS` | int | `300` | Telegram auth data expiration |

### Economy

| Setting | Env Variable | Type | Default | Description |
|---------|-------------|------|---------|-------------|
| Starting gold | `ECONOMY__STARTING_GOLD` | int | `500` | Gold granted on character creation |
| Starting tokecoin | `ECONOMY__STARTING_TOKECOIN` | int | `500` | Tokecoin granted on character creation |
| Breeding cost | `ECONOMY__COST__BREEDING_BASE` | int | `100` | Base breeding cost in gold |
| Evolution cost | `ECONOMY__COST__EVOLUTION_BASE` | int | `50` | Base evolution cost in gold |
| Tournament entry | `ECONOMY__COST__TOURNAMENT_ENTRY` | int | `100` | Tournament entry fee |
| Marketplace fee % | `ECONOMY__COST__MARKETPLACE_FEE_PERCENT` | int | `5` | Auction marketplace fee percentage |
| PVP reward | `ECONOMY__REWARD__PVP_VICTORY` | int | `10` | Gold reward for PVP victory |
| PVE reward | `ECONOMY__REWARD__PVE_COMPLETION` | int | `5` | Gold reward for PVE completion |
| Quest reward | `ECONOMY__REWARD__QUEST_REWARD` | int | `20` | Default quest completion reward |
| Tournament 1st | `ECONOMY__REWARD__TOURNAMENT_1ST` | int | `500` | First place prize |
| Tournament 2nd | `ECONOMY__REWARD__TOURNAMENT_2ND` | int | `250` | Second place prize |
| Tournament 3rd | `ECONOMY__REWARD__TOURNAMENT_3RD` | int | `125` | Third place prize |

### Game Mechanics

| Setting | Env Variable | Type | Default | Description |
|---------|-------------|------|---------|-------------|
| Max party size | `GAME__MAX_PARTY_SIZE` | int | `6` | Maximum creatures in party |
| Max move slots | `GAME__MAX_MOVE_SLOTS` | int | `4` | Maximum moves per creature |
| Max IV value | `GAME__MAX_IV_VALUE` | int | `31` | Maximum individual value per stat |
| Max EV per stat | `GAME__MAX_EV_PER_STAT` | int | `252` | Maximum effort value per stat |
| Max EV total | `GAME__MAX_EV_TOTAL` | int | `510` | Maximum total effort values |
| Shiny rate | `GAME__SHINY_RATE_BASE` | int | `4096` | 1/N chance of shiny encounter |
| Critical hit rate | `GAME__CRITICAL_HIT_BASE_RATE` | float | `0.0417` | Base critical hit probability (1/24) |
| Critical multiplier | `GAME__CRITICAL_HIT_MULTIPLIER` | float | `1.5` | Critical hit damage multiplier |
| STAB multiplier | `GAME__STAB_MULTIPLIER` | float | `1.5` | Same-type attack bonus |
| Weather duration | `GAME__WEATHER_DURATION_TURNS` | int | `5` | Weather effect duration in turns |
| Max breed count | `GAME__MAX_BREED_COUNT` | int | `7` | Maximum breed count per creature |
| Auction min hours | `GAME__AUCTION_MIN_DURATION_HOURS` | int | `12` | Minimum auction duration |
| Auction max hours | `GAME__AUCTION_MAX_DURATION_HOURS` | int | `48` | Maximum auction duration |
| Tournament min | `GAME__TOURNAMENT_MIN_PARTICIPANTS` | int | `2` | Minimum tournament participants |
| Tournament max | `GAME__TOURNAMENT_MAX_PARTICIPANTS` | int | `256` | Maximum tournament participants |
| Sprite base URL | `SPRITES__BASE_URL` | str | `""` | CDN base URL for sprite assets |

## Design Principles

1. **No hardcoded game numbers**: every balance-affecting value comes from config
2. **Sensible defaults**: the game works out of the box without any env vars set
3. **`SecretStr` for secrets**: JWT secret, bot tokens, DB password — never logged or serialized
4. **Nested delimiter `__`**: clear hierarchy in env vars (e.g., `ECONOMY__COST__BREEDING_BASE`)
5. **`extra="ignore"`**: unknown env vars don't crash the app
6. **Per-environment overrides**: same defaults in dev, override in production via env

## Extending Configuration

To add a new config section:

```python
# 1. Define the settings model
class MyFeatureSettings(BaseModel):
    enabled: bool = True
    timeout_seconds: int = 30
    api_key: SecretStr = SecretStr("")

# 2. Add to Config class
class Config(BaseSettings):
    ...
    my_feature: MyFeatureSettings = MyFeatureSettings()

# 3. Set via env vars
# MY_FEATURE__ENABLED=false
# MY_FEATURE__TIMEOUT_SECONDS=60
# MY_FEATURE__API_KEY=secret-key

# 4. Access in code
from src.config import settings
if settings.my_feature.enabled:
    ...
```

## Game Balance Tuning Tables

### Economy: Costs

| Operation | Config Path | Default | Formula |
|-----------|-----------|---------|---------|
| Breeding | `economy.cost.breeding_base` | 100 | `base * 2^(rarity_sum - 2)` |
| Evolution | `economy.cost.evolution_base` | 50 | `base * stage` |
| Tournament entry | `economy.cost.tournament_entry` | 100 | flat |
| Crafting (common) | `economy.cost.craft_common` | 10 | flat |
| Crafting (legendary) | `economy.cost.craft_legendary` | 250 | flat |
| Marketplace fee | `economy.cost.marketplace_fee_percent` | 5% | `price * fee / 100` |
| Move relearn | `economy.cost.move_relearn` | 20 | flat |
| Name change | `economy.cost.name_change` | 50 | flat |

### Economy: Rewards

| Source | Config Path | Default |
|--------|-----------|---------|
| PVP victory | `economy.reward.pvp_victory` | 10 |
| PVE completion | `economy.reward.pve_completion` | 5 |
| Quest completion | `economy.reward.quest_reward` | 20 |
| Daily challenge | `economy.reward.daily_challenge` | 15 |
| Weekly challenge | `economy.reward.weekly_challenge` | 100 |
| First catch daily | `economy.reward.first_catch_daily` | 5 |

### Creature Mechanics

| Mechanic | Config Path | Default |
|----------|-----------|---------|
| Max party size | `game.max_party_size` | 6 |
| Max moves | `game.max_move_slots` | 4 |
| IV range | `0` — `game.max_iv_value` | 0-31 |
| EV per stat cap | `game.max_ev_per_stat` | 252 |
| EV total cap | `game.max_ev_total` | 510 |
| Shiny chance | `1 / game.shiny_rate_base` | 1/4096 |
| Happiness evolution | `game.happiness_evolution_threshold` | 220 |
| Max breed count | `game.max_breed_count` | 7 |

### Battle Mechanics

| Mechanic | Config Path | Default |
|----------|-----------|---------|
| Critical hit base | `game.critical_hit_base_rate` | 1/24 |
| Critical hit high | `game.critical_hit_high_rate` | 1/8 |
| Critical multiplier | `game.critical_hit_multiplier` | 1.5x |
| STAB bonus | `game.stab_multiplier` | 1.5x |
| Weather turns | `game.weather_duration_turns` | 5 |
