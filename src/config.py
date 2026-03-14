import sys
from pathlib import Path
from typing import Literal

import loguru
from loguru import logger
from pydantic import BaseModel, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

__all__ = ("settings",)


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


class SentrySettings(BaseModel):
    dsn: SecretStr = SecretStr("")
    enable_tracing: bool = True
    traces_sample_rate: float = 1.0
    profiles_sample_rate: float = 1.0


class CORSSettings(BaseModel):
    allow_origins: list[str] = ["*"]
    allow_origin_regex: str | None = None
    allow_credentials: bool = True
    allow_methods: list[str] = ["*"]
    allow_headers: list[str] = ["*"]
    expose_headers: list[str] = []
    max_age: int = 600


class BucketConfig(BaseModel):
    limit: int
    window_seconds: int = 60


class EndpointRuleConfig(BaseModel):
    methods: list[str]
    path_prefix: str
    bucket_name: str
    limit: int
    window_seconds: int = 60


class RateLimitSettings(BaseModel):
    enabled: bool = True
    ip: BucketConfig = BucketConfig(limit=300, window_seconds=60)
    account: BucketConfig = BucketConfig(limit=200, window_seconds=60)
    cache_max_size: int = 50_000
    cache_ttl: int = 120
    endpoint_rules: list[EndpointRuleConfig] = [
        EndpointRuleConfig(methods=["POST"], path_prefix="/v1/auth", bucket_name="post_auth", limit=10),
        EndpointRuleConfig(methods=["POST"], path_prefix="/v1/battles", bucket_name="post_battles", limit=20),
        EndpointRuleConfig(methods=["GET"], path_prefix="/v1/creatures", bucket_name="get_creatures", limit=60),
        EndpointRuleConfig(methods=["GET"], path_prefix="/v1/", bucket_name="get_other", limit=120),
        EndpointRuleConfig(
            methods=["POST", "PUT", "DELETE", "PATCH"], path_prefix="/v1/", bucket_name="mutate_other", limit=40
        ),
    ]


class JWTSettings(BaseModel):
    secret: SecretStr = SecretStr("dev-secret-change-in-production!")
    algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    access_token_ttl_minutes: int = 30
    refresh_token_ttl_days: int = 7
    cookie_secure: bool = True
    cookie_samesite: Literal["strict", "lax", "none"] = "none"


class TonSettings(BaseModel):
    network: Literal["mainnet", "testnet"] = "mainnet"
    allowed_domains: list[str] = []
    proof_ttl_seconds: int = 300
    base_breeding_fee_nanoton: int = 500_000_000


class TelegramSettings(BaseModel):
    bot_token: SecretStr = SecretStr("")
    auth_ttl_seconds: int = 300
    oauth_client_secret: SecretStr = SecretStr("")
    oauth_allowed_hosts: list[str] = []
    webhook_secret: SecretStr = SecretStr("")
    webhook_url: str = ""
    bot_username: str = "tokemonsbot"
    challenge_ttl_minutes: int = 10
    challenge_preview_image_url: str = ""
    # Public backend URL (e.g. "https://api.tokemons.io").
    # Used to build image URLs that Telegram fetches for inline challenge cards.
    public_base_url: str = ""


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
    first_catch_daily: int = 5
    tournament_1st: int = 500
    tournament_2nd: int = 250
    tournament_3rd: int = 125
    tournament_top_8: int = 50
    achievement_bronze: int = 10
    achievement_silver: int = 25
    achievement_gold: int = 50
    achievement_platinum: int = 100
    gym_badge: int = 50
    elite_four_victory: int = 200


class EconomySettings(BaseModel):
    starting_gold: int = 500
    starting_tokecoin: int = 500
    cost: EconomyCostSettings = EconomyCostSettings()
    reward: EconomyRewardSettings = EconomyRewardSettings()


class GameSettings(BaseModel):
    max_party_size: int = 6
    max_move_slots: int = 4
    max_iv_value: int = 31
    max_ev_per_stat: int = 252
    max_ev_total: int = 510
    shiny_rate_base: int = 4096
    critical_hit_base_rate: float = 0.0417
    critical_hit_high_rate: float = 0.125
    critical_hit_multiplier: float = 1.5
    stab_multiplier: float = 1.5
    weather_duration_turns: int = 5
    max_breed_count: int = 7
    auction_min_duration_hours: int = 12
    auction_max_duration_hours: int = 48
    tournament_min_participants: int = 2
    tournament_max_participants: int = 256
    happiness_evolution_threshold: int = 220
    happiness_default_wild: int = 70
    happiness_default_egg: int = 120
    auction_settlement_batch_size: int = 100
    tournament_match_timeout_minutes: int = 30
    tournament_forfeit_no_show_minutes: int = 10


class SpriteSettings(BaseModel):
    base_url: str = ""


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
    jwt: JWTSettings = JWTSettings()
    ton: TonSettings = TonSettings()
    telegram: TelegramSettings = TelegramSettings()
    economy: EconomySettings = EconomySettings()
    game: GameSettings = GameSettings()
    sprites: SpriteSettings = SpriteSettings()

    allowed_frontend_origins: list[str] = []

    # Swagger TonConnect
    swagger_tonconnect_manifest_url: str = ""
    # Swagger Telegram OAuth
    swagger_telegram_oauth_enabled: bool = False

    model_config = SettingsConfigDict(
        env_file=f"{root_dir}/.env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        validate_assignment=True,
        env_nested_delimiter="__",
        extra="ignore",  # ignores extra keys from env file
    )


settings = Config()

# Logging Configuration
logger.remove(0)


def _format_log_record(record: "loguru.Record") -> str:
    """Format log record with optional request_id."""
    base = "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <red>[{level}]</red> | "
    # Include request_id if present in extra context
    if record["extra"].get("request_id"):
        base += "<yellow>[{extra[request_id]}]</yellow> | "
    base += "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan>: <green>{message}</green>\n"
    return base


logger.add(
    sys.stderr,
    format=_format_log_record,
    colorize=True,
    level=settings.logging_level,
    backtrace=True,
    diagnose=True,
)
