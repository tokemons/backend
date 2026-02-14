# Configuration Architecture

## Overview

All configuration uses Pydantic BaseSettings with nested models. Environment variables use `__` as nested delimiter. All game balance numbers are configurable via env vars with sensible defaults.

## Current Config Structure

```python
# src/config.py (existing)
class Config(BaseSettings):
    root_dir: Path
    logging_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    environment: str = "development"
    project_title: str = "Tokemons API"
    project_description: str = "Tokemons API"

    db: DbSettings
    sentry: SentrySettings
    cors: CORSSettings
    rate_limit: RateLimitSettings

    model_config = SettingsConfigDict(
        env_nested_delimiter="__",
        extra="ignore",
    )
```

## Extended Config Sections

The following sections should be added to `Config` as the modules are implemented:

### JWT Settings

```python
class JWTSettings(BaseModel):
    secret: SecretStr = SecretStr("change-me-in-production")
    algorithm: str = "HS256"
    access_token_ttl_minutes: int = 30
    refresh_token_ttl_days: int = 7
    cookie_secure: bool = True        # False for local dev
    cookie_samesite: str = "lax"
    cookie_domain: str | None = None  # None = current domain
```

```env
JWT__SECRET=your-secret-key
JWT__ALGORITHM=HS256
JWT__ACCESS_TOKEN_TTL_MINUTES=30
JWT__REFRESH_TOKEN_TTL_DAYS=7
JWT__COOKIE_SECURE=true
```

### TON Settings

```python
class TonSettings(BaseModel):
    network: str = "mainnet"                # mainnet or testnet
    allowed_domains: list[str] = []         # domains for TON Connect
    proof_ttl_seconds: int = 300            # proof payload expiration
    base_breeding_fee_nanoton: int = 500_000_000  # 0.5 TON
```

```env
TON__NETWORK=mainnet
TON__ALLOWED_DOMAINS=["tokemons.io"]
TON__PROOF_TTL_SECONDS=300
TON__BASE_BREEDING_FEE_NANOTON=500000000
```

### Telegram Settings

```python
class TelegramSettings(BaseModel):
    bot_token: SecretStr = SecretStr("")
    auth_ttl_seconds: int = 300
```

```env
TELEGRAM__BOT_TOKEN=123456:ABC-DEF
TELEGRAM__AUTH_TTL_SECONDS=300
```

### Economy Settings

All costs and rewards are configurable. Defaults allow immediate gameplay.

```python
class EconomyCostSettings(BaseModel):
    breeding_base: int = 100
    evolution_base: int = 50
    tournament_entry: int = 100
    craft_common: int = 10
    craft_uncommon: int = 25
    craft_rare: int = 50
    craft_epic: int = 100
    craft_legendary: int = 250
    marketplace_fee_percent: int = 5
    move_relearn: int = 20
    name_change: int = 50

class EconomyRewardSettings(BaseModel):
    pvp_victory: int = 10
    pve_completion: int = 5
    quest_reward: int = 20
    daily_challenge: int = 15
    weekly_challenge: int = 100
    tournament_1st: int = 500
    tournament_2nd: int = 250
    tournament_3rd: int = 125
    tournament_top_8: int = 50
    achievement_bronze: int = 10
    achievement_silver: int = 25
    achievement_gold: int = 50
    achievement_platinum: int = 100
    first_catch_daily: int = 5
    gym_badge: int = 50
    elite_four_victory: int = 200

class EconomySettings(BaseModel):
    starting_gold: int = 500
    starting_tokecoin: int = 500
    cost: EconomyCostSettings = EconomyCostSettings()
    reward: EconomyRewardSettings = EconomyRewardSettings()
```

```env
ECONOMY__STARTING_GOLD=500
ECONOMY__STARTING_TOKECOIN=500
ECONOMY__COST__BREEDING_BASE=100
ECONOMY__COST__MARKETPLACE_FEE_PERCENT=5
ECONOMY__REWARD__PVP_VICTORY=10
ECONOMY__REWARD__TOURNAMENT_1ST=500
```

### Game Settings

```python
class GameSettings(BaseModel):
    # Creatures
    max_party_size: int = 6
    max_move_slots: int = 4
    max_iv_value: int = 31
    max_ev_per_stat: int = 252
    max_ev_total: int = 510
    shiny_rate_base: int = 4096
    max_catch_rate: int = 255
    happiness_default_wild: int = 70
    happiness_default_egg: int = 120
    happiness_evolution_threshold: int = 220
    max_breed_count: int = 7

    # Battle
    critical_hit_base_rate: float = 1 / 24
    critical_hit_high_rate: float = 1 / 8
    critical_hit_multiplier: float = 1.5
    weather_duration_turns: int = 5
    stab_multiplier: float = 1.5

    # Auctions
    auction_min_duration_hours: int = 12
    auction_max_duration_hours: int = 48
    auction_default_bid_increment: int = 1
    auction_settlement_batch_size: int = 100

    # Tournaments
    tournament_min_participants: int = 2
    tournament_max_participants: int = 256
    tournament_match_timeout_minutes: int = 30
    tournament_forfeit_no_show_minutes: int = 10
```

```env
GAME__MAX_PARTY_SIZE=6
GAME__SHINY_RATE_BASE=4096
GAME__CRITICAL_HIT_MULTIPLIER=1.5
GAME__AUCTION_MIN_DURATION_HOURS=12
GAME__TOURNAMENT_MAX_PARTICIPANTS=256
```

### Sprite Settings

```python
class SpriteSettings(BaseModel):
    base_url: str = ""  # S3/CDN base URL for sprite assets
```

```env
SPRITES__BASE_URL=https://cdn.tokemons.io/sprites
```

## Full Config Class

```python
class Config(BaseSettings):
    root_dir: Path = Path(__file__).parent.parent.resolve()
    logging_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    environment: str = "development"

    project_title: str = "Tokemons API"
    project_description: str = "Tokemons API"

    # Infrastructure
    db: DbSettings = DbSettings()
    sentry: SentrySettings = SentrySettings()
    cors: CORSSettings = CORSSettings()
    rate_limit: RateLimitSettings = RateLimitSettings()

    # Auth
    jwt: JWTSettings = JWTSettings()
    ton: TonSettings = TonSettings()
    telegram: TelegramSettings = TelegramSettings()

    # Game
    economy: EconomySettings = EconomySettings()
    game: GameSettings = GameSettings()
    sprites: SpriteSettings = SpriteSettings()

    model_config = SettingsConfigDict(
        env_file=f"{root_dir}/.env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        validate_assignment=True,
        env_nested_delimiter="__",
        extra="ignore",
    )
```

## Env Naming Convention

Pattern: `SECTION__SUBSECTION__FIELD`

| Setting | Env Variable | Default |
|---------|-------------|---------|
| JWT secret | `JWT__SECRET` | (must set) |
| Access token TTL | `JWT__ACCESS_TOKEN_TTL_MINUTES` | 30 |
| TON network | `TON__NETWORK` | mainnet |
| Breeding cost | `ECONOMY__COST__BREEDING_BASE` | 100 |
| PVP reward | `ECONOMY__REWARD__PVP_VICTORY` | 10 |
| Starting gold | `ECONOMY__STARTING_GOLD` | 500 |
| Max party size | `GAME__MAX_PARTY_SIZE` | 6 |
| Shiny rate | `GAME__SHINY_RATE_BASE` | 4096 |
| DB host | `DB__HOST` | localhost |
| CORS origins | `CORS__ALLOW_ORIGINS` | ["*"] |
| Rate limit RPM | `RATE_LIMIT__REQUESTS_PER_MINUTE` | 60 |

## Usage in Code

```python
from src.config import settings

# Access any setting
secret = settings.jwt.secret.get_secret_value()
starting_gold = settings.economy.starting_gold
max_party = settings.game.max_party_size
breeding_cost = settings.economy.cost.breeding_base

# Scaling formulas reference config
def calculate_breeding_cost(rarity_sum: int) -> int:
    return settings.economy.cost.breeding_base * (2 ** (rarity_sum - 2))

def calculate_evolution_cost(stage: int) -> int:
    return settings.economy.cost.evolution_base * stage
```

## Design Principles

1. **No hardcoded game numbers**: every balance-affecting value comes from config
2. **Sensible defaults**: the game works out of the box without any env vars set
3. **SecretStr for secrets**: JWT secret, bot tokens, DB password — never logged
4. **Nested delimiter `__`**: clear hierarchy in env vars
5. **`extra="ignore"`**: unknown env vars don't crash the app
6. **Per-environment overrides**: same defaults in dev, override in production via env
