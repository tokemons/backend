from __future__ import annotations

from src.modules.battles.engine.abilities import (
    apply_on_entry_ability,
    check_type_immunity,
    get_low_hp_type_boost,
    get_weather_speed_multiplier,
)
from src.modules.creature_species.constants import AbilityEffectType
from tests.factories.battles import build_creature_battle_state


class TestApplyOnEntryAbility:
    def test_intimidate_lowers_attack(self) -> None:
        entering = build_creature_battle_state(
            ability_slug="intimidate",
            ability_effect_type=AbilityEffectType.ON_ENTRY_STAT_CHANGE,
        )
        opponent = build_creature_battle_state()
        events = apply_on_entry_ability(entering, opponent)
        assert opponent.stat_stages["attack"] == -1
        assert any(e.event_type == "stat_change" for e in events)

    def test_intimidate_stacks(self) -> None:
        entering = build_creature_battle_state(
            ability_slug="intimidate",
            ability_effect_type=AbilityEffectType.ON_ENTRY_STAT_CHANGE,
        )
        opponent = build_creature_battle_state(
            stat_stages={"attack": -3, "defense": 0, "special_attack": 0, "special_defense": 0, "speed": 0},
        )
        apply_on_entry_ability(entering, opponent)
        assert opponent.stat_stages["attack"] == -4

    def test_intimidate_caps_at_minus_six(self) -> None:
        entering = build_creature_battle_state(
            ability_slug="intimidate",
            ability_effect_type=AbilityEffectType.ON_ENTRY_STAT_CHANGE,
        )
        opponent = build_creature_battle_state(
            stat_stages={"attack": -6, "defense": 0, "special_attack": 0, "special_defense": 0, "speed": 0},
        )
        apply_on_entry_ability(entering, opponent)
        assert opponent.stat_stages["attack"] == -6

    def test_non_entry_ability_no_effect(self) -> None:
        entering = build_creature_battle_state(
            ability_slug="blaze",
            ability_effect_type=AbilityEffectType.LOW_HP_TYPE_BOOST,
        )
        opponent = build_creature_battle_state()
        events = apply_on_entry_ability(entering, opponent)
        assert events == []
        assert opponent.stat_stages["attack"] == 0


class TestCheckTypeImmunity:
    def test_levitate_immune_ground(self) -> None:
        defender = build_creature_battle_state(
            ability_slug="levitate",
            ability_effect_type=AbilityEffectType.TYPE_IMMUNITY,
        )
        assert check_type_immunity(defender, "ground") is True

    def test_levitate_not_immune_fire(self) -> None:
        defender = build_creature_battle_state(
            ability_slug="levitate",
            ability_effect_type=AbilityEffectType.TYPE_IMMUNITY,
        )
        assert check_type_immunity(defender, "fire") is False

    def test_no_ability_no_immunity(self) -> None:
        defender = build_creature_battle_state(ability_slug=None, ability_effect_type=None)
        assert check_type_immunity(defender, "ground") is False

    def test_water_absorb_immune_water(self) -> None:
        defender = build_creature_battle_state(
            ability_slug="water-absorb",
            ability_effect_type=AbilityEffectType.TYPE_IMMUNITY,
        )
        assert check_type_immunity(defender, "water") is True


class TestGetLowHpTypeBoost:
    def test_blaze_at_low_hp(self) -> None:
        creature = build_creature_battle_state(
            ability_slug="blaze",
            ability_effect_type=AbilityEffectType.LOW_HP_TYPE_BOOST,
            current_hp=30,
            max_hp=100,
        )
        assert get_low_hp_type_boost(creature, "fire") == 1.5

    def test_blaze_at_high_hp(self) -> None:
        creature = build_creature_battle_state(
            ability_slug="blaze",
            ability_effect_type=AbilityEffectType.LOW_HP_TYPE_BOOST,
            current_hp=80,
            max_hp=100,
        )
        assert get_low_hp_type_boost(creature, "fire") == 1.0

    def test_blaze_wrong_type(self) -> None:
        creature = build_creature_battle_state(
            ability_slug="blaze",
            ability_effect_type=AbilityEffectType.LOW_HP_TYPE_BOOST,
            current_hp=10,
            max_hp=100,
        )
        assert get_low_hp_type_boost(creature, "water") == 1.0

    def test_no_ability(self) -> None:
        creature = build_creature_battle_state(ability_slug=None, ability_effect_type=None)
        assert get_low_hp_type_boost(creature, "fire") == 1.0


class TestGetWeatherSpeedMultiplier:
    def test_swift_swim_in_rain(self) -> None:
        creature = build_creature_battle_state(
            ability_slug="swift-swim",
            ability_effect_type=AbilityEffectType.WEATHER_SPEED_BOOST,
        )
        assert get_weather_speed_multiplier(creature, "rain") == 2.0

    def test_swift_swim_in_sun(self) -> None:
        creature = build_creature_battle_state(
            ability_slug="swift-swim",
            ability_effect_type=AbilityEffectType.WEATHER_SPEED_BOOST,
        )
        assert get_weather_speed_multiplier(creature, "sun") == 1.0

    def test_chlorophyll_in_sun(self) -> None:
        creature = build_creature_battle_state(
            ability_slug="chlorophyll",
            ability_effect_type=AbilityEffectType.WEATHER_SPEED_BOOST,
        )
        assert get_weather_speed_multiplier(creature, "sun") == 2.0

    def test_no_ability(self) -> None:
        creature = build_creature_battle_state(ability_slug=None, ability_effect_type=None)
        assert get_weather_speed_multiplier(creature, "rain") == 1.0


class TestCheckTypeImmunityNullSlug:
    def test_ability_slug_none_with_type_immunity_effect(self) -> None:
        """ability_slug=None but effect_type=TYPE_IMMUNITY returns False."""
        defender = build_creature_battle_state(
            ability_slug=None,
            ability_effect_type=AbilityEffectType.TYPE_IMMUNITY,
        )
        assert check_type_immunity(defender, "ground") is False


class TestGetLowHpTypeBoostNullSlug:
    def test_ability_slug_none_with_low_hp_effect(self) -> None:
        """ability_slug=None but effect_type=LOW_HP_TYPE_BOOST returns 1.0."""
        creature = build_creature_battle_state(
            ability_slug=None,
            ability_effect_type=AbilityEffectType.LOW_HP_TYPE_BOOST,
            current_hp=10,
            max_hp=100,
        )
        assert get_low_hp_type_boost(creature, "fire") == 1.0


class TestGetWeatherSpeedMultiplierNullSlug:
    def test_ability_slug_none_with_weather_speed_effect(self) -> None:
        """ability_slug=None but effect_type=WEATHER_SPEED_BOOST returns 1.0."""
        creature = build_creature_battle_state(
            ability_slug=None,
            ability_effect_type=AbilityEffectType.WEATHER_SPEED_BOOST,
        )
        assert get_weather_speed_multiplier(creature, "rain") == 1.0
