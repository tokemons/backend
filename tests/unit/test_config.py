import pytest
from pydantic import SecretStr

from src.config import (
    Config,
    EconomyCostSettings,
    EconomyRewardSettings,
    EconomySettings,
    GameSettings,
    JWTSettings,
    SpriteSettings,
    TelegramSettings,
    TonSettings,
)


class TestJWTSettings:
    def test_defaults(self) -> None:
        s = JWTSettings()
        assert s.secret == SecretStr("dev-secret-change-in-production!")
        assert s.algorithm == "HS256"
        assert s.access_token_ttl_minutes == 30
        assert s.refresh_token_ttl_days == 7
        assert s.cookie_secure is True
        assert s.cookie_samesite == "lax"


class TestTonSettings:
    def test_defaults(self) -> None:
        s = TonSettings()
        assert s.network == "mainnet"
        assert s.allowed_domains == []
        assert s.proof_ttl_seconds == 300
        assert s.base_breeding_fee_nanoton == 500_000_000


class TestTelegramSettings:
    def test_defaults(self) -> None:
        s = TelegramSettings()
        assert s.bot_token == SecretStr("")
        assert s.auth_ttl_seconds == 300


class TestEconomyCostSettings:
    def test_defaults(self) -> None:
        s = EconomyCostSettings()
        assert s.breeding_base == 100
        assert s.evolution_base == 50
        assert s.tournament_entry == 100
        assert s.craft_common == 10
        assert s.craft_uncommon == 25
        assert s.craft_rare == 50
        assert s.craft_epic == 100
        assert s.craft_legendary == 250
        assert s.marketplace_fee_percent == 5
        assert s.move_relearn == 20
        assert s.name_change == 50


class TestEconomyRewardSettings:
    def test_defaults(self) -> None:
        s = EconomyRewardSettings()
        assert s.pvp_victory == 10
        assert s.pve_completion == 5
        assert s.quest_reward == 20
        assert s.daily_challenge == 15
        assert s.weekly_challenge == 100
        assert s.first_catch_daily == 5
        assert s.tournament_1st == 500
        assert s.tournament_2nd == 250
        assert s.tournament_3rd == 125
        assert s.tournament_top_8 == 50
        assert s.achievement_bronze == 10
        assert s.achievement_silver == 25
        assert s.achievement_gold == 50
        assert s.achievement_platinum == 100
        assert s.gym_badge == 50
        assert s.elite_four_victory == 200


class TestEconomySettings:
    def test_defaults(self) -> None:
        s = EconomySettings()
        assert s.starting_gold == 500
        assert s.starting_tokecoin == 500
        assert isinstance(s.cost, EconomyCostSettings)
        assert isinstance(s.reward, EconomyRewardSettings)


class TestGameSettings:
    def test_defaults(self) -> None:
        s = GameSettings()
        assert s.max_party_size == 6
        assert s.max_move_slots == 4
        assert s.max_iv_value == 31
        assert s.max_ev_per_stat == 252
        assert s.max_ev_total == 510
        assert s.shiny_rate_base == 4096
        assert s.critical_hit_base_rate == pytest.approx(0.0417)
        assert s.critical_hit_high_rate == pytest.approx(0.125)
        assert s.critical_hit_multiplier == pytest.approx(1.5)
        assert s.stab_multiplier == pytest.approx(1.5)
        assert s.weather_duration_turns == 5
        assert s.max_breed_count == 7
        assert s.auction_min_duration_hours == 12
        assert s.auction_max_duration_hours == 48
        assert s.tournament_min_participants == 2
        assert s.tournament_max_participants == 256
        assert s.happiness_evolution_threshold == 220
        assert s.happiness_default_wild == 70
        assert s.happiness_default_egg == 120
        assert s.auction_settlement_batch_size == 100
        assert s.tournament_match_timeout_minutes == 30
        assert s.tournament_forfeit_no_show_minutes == 10


class TestSpriteSettings:
    def test_defaults(self) -> None:
        s = SpriteSettings()
        assert s.base_url == ""


class TestConfigIntegration:
    def test_config_has_new_settings(self) -> None:
        from src.config import settings

        assert isinstance(settings.jwt, JWTSettings)
        assert isinstance(settings.ton, TonSettings)
        assert isinstance(settings.telegram, TelegramSettings)
        assert isinstance(settings.economy, EconomySettings)
        assert isinstance(settings.game, GameSettings)
        assert isinstance(settings.sprites, SpriteSettings)

    def test_env_override_nested(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ECONOMY__STARTING_GOLD", "1000")
        cfg = Config()
        assert cfg.economy.starting_gold == 1000

    def test_env_override_deeply_nested(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ECONOMY__COST__BREEDING_BASE", "200")
        cfg = Config()
        assert cfg.economy.cost.breeding_base == 200
