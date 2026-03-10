from __future__ import annotations

from unittest.mock import patch

from src.modules.battles.constants import StatusEffect
from src.modules.battles.engine.damage import (
    calculate_damage,
    calculate_type_effectiveness,
    get_effective_stat,
)
from src.modules.creature_species.constants import AbilityEffectType
from src.modules.maps.constants import Weather
from tests.factories.battles import build_creature_battle_state


class TestGetEffectiveStat:
    def test_base_stat_no_stages(self) -> None:
        creature = build_creature_battle_state(base_stats={"attack": 100})
        assert get_effective_stat(creature, "attack") == 100

    def test_positive_stage(self) -> None:
        creature = build_creature_battle_state(
            base_stats={"attack": 100},
            stat_stages={"attack": 2, "defense": 0, "special_attack": 0, "special_defense": 0, "speed": 0},
        )
        # Stage +2 = 4/2 = 2.0x → 200
        assert get_effective_stat(creature, "attack") == 200

    def test_negative_stage(self) -> None:
        creature = build_creature_battle_state(
            base_stats={"attack": 100},
            stat_stages={"attack": -2, "defense": 0, "special_attack": 0, "special_defense": 0, "speed": 0},
        )
        # Stage -2 = 2/4 = 0.5x → 50
        assert get_effective_stat(creature, "attack") == 50

    def test_ignore_negative_stages(self) -> None:
        creature = build_creature_battle_state(
            base_stats={"attack": 100},
            stat_stages={"attack": -3, "defense": 0, "special_attack": 0, "special_defense": 0, "speed": 0},
        )
        assert get_effective_stat(creature, "attack", ignore_negative=True) == 100

    def test_ignore_positive_stages(self) -> None:
        creature = build_creature_battle_state(
            base_stats={"defense": 80},
            stat_stages={"attack": 0, "defense": 3, "special_attack": 0, "special_defense": 0, "speed": 0},
        )
        assert get_effective_stat(creature, "defense", ignore_positive=True) == 80

    def test_minimum_stat_is_one(self) -> None:
        creature = build_creature_battle_state(
            base_stats={"attack": 1},
            stat_stages={"attack": -6, "defense": 0, "special_attack": 0, "special_defense": 0, "speed": 0},
        )
        assert get_effective_stat(creature, "attack") >= 1


class TestCalculateTypeEffectiveness:
    def test_super_effective(self) -> None:
        assert calculate_type_effectiveness("fire", ["grass"]) == 2.0

    def test_not_very_effective(self) -> None:
        assert calculate_type_effectiveness("fire", ["water"]) == 0.5

    def test_immune(self) -> None:
        assert calculate_type_effectiveness("normal", ["ghost"]) == 0.0

    def test_neutral(self) -> None:
        assert calculate_type_effectiveness("fire", ["normal"]) == 1.0

    def test_dual_type_4x(self) -> None:
        # Fire vs Grass/Bug = 2.0 * 2.0 = 4.0
        assert calculate_type_effectiveness("fire", ["grass", "bug"]) == 4.0

    def test_dual_type_cancel(self) -> None:
        # Fire vs Water/Grass = 0.5 * 2.0 = 1.0
        assert calculate_type_effectiveness("fire", ["water", "grass"]) == 1.0


class TestCalculateDamage:
    def test_basic_physical_damage(self) -> None:
        attacker = build_creature_battle_state(
            level=50,
            base_stats={"attack": 100, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 95},
            types=["normal"],
        )
        defender = build_creature_battle_state(
            level=50,
            base_stats={"attack": 80, "defense": 100, "special_attack": 90, "special_defense": 85, "speed": 95},
            types=["normal"],
        )
        damage, _events = calculate_damage(
            attacker,
            defender,
            move_power=80,
            move_type="fire",
            move_category="physical",
            weather=Weather.CLEAR,
            random_factor=1.0,
        )
        assert damage > 0

    def test_stab_bonus(self) -> None:
        attacker = build_creature_battle_state(
            level=50,
            base_stats={"attack": 100, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 95},
            types=["fire"],
        )
        defender = build_creature_battle_state(
            level=50,
            base_stats={"attack": 80, "defense": 100, "special_attack": 90, "special_defense": 85, "speed": 95},
            types=["normal"],
        )
        # Patch crit chance to 0 so it never crits (avoids flaky results)
        with patch("src.modules.battles.engine.damage.random.random", return_value=1.0):
            damage_stab, _ = calculate_damage(
                attacker,
                defender,
                move_power=80,
                move_type="fire",
                move_category="physical",
                weather=Weather.CLEAR,
                random_factor=1.0,
            )

            attacker_no_stab = build_creature_battle_state(
                creature_id=attacker.creature_id,
                owner_character_id=attacker.owner_character_id,
                level=50,
                base_stats={"attack": 100, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 95},
                types=["water"],
            )
            damage_no_stab, _ = calculate_damage(
                attacker_no_stab,
                defender,
                move_power=80,
                move_type="fire",
                move_category="physical",
                weather=Weather.CLEAR,
                random_factor=1.0,
            )

        assert damage_stab > damage_no_stab

    def test_type_immunity_returns_zero(self) -> None:
        attacker = build_creature_battle_state(types=["normal"])
        defender = build_creature_battle_state(types=["ghost"])
        damage, events = calculate_damage(
            attacker,
            defender,
            move_power=80,
            move_type="normal",
            move_category="physical",
            weather=Weather.CLEAR,
            random_factor=1.0,
        )
        assert damage == 0
        assert any(e.event_type == "immune" for e in events)

    def test_burn_halves_physical_attack(self) -> None:
        attacker = build_creature_battle_state(
            level=50,
            base_stats={"attack": 100, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 95},
            types=["fire"],
            status_effect=StatusEffect.BURN,
        )
        defender = build_creature_battle_state(
            level=50,
            base_stats={"attack": 80, "defense": 100, "special_attack": 90, "special_defense": 85, "speed": 95},
            types=["normal"],
        )

        attacker_healthy = build_creature_battle_state(
            creature_id=attacker.creature_id,
            owner_character_id=attacker.owner_character_id,
            level=50,
            base_stats={"attack": 100, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 95},
            types=["fire"],
        )

        with patch("src.modules.battles.engine.damage.random.random", return_value=1.0):
            damage_burned, _ = calculate_damage(
                attacker,
                defender,
                move_power=80,
                move_type="normal",
                move_category="physical",
                weather=Weather.CLEAR,
                random_factor=1.0,
            )
            damage_healthy, _ = calculate_damage(
                attacker_healthy,
                defender,
                move_power=80,
                move_type="normal",
                move_category="physical",
                weather=Weather.CLEAR,
                random_factor=1.0,
            )

        assert damage_burned < damage_healthy

    def test_weather_sun_boosts_fire(self) -> None:
        attacker = build_creature_battle_state(types=["fire"], level=50)
        defender = build_creature_battle_state(types=["normal"], level=50)

        damage_sun, _ = calculate_damage(
            attacker,
            defender,
            move_power=80,
            move_type="fire",
            move_category="special",
            weather=Weather.SUN,
            random_factor=1.0,
        )
        damage_clear, _ = calculate_damage(
            attacker,
            defender,
            move_power=80,
            move_type="fire",
            move_category="special",
            weather=Weather.CLEAR,
            random_factor=1.0,
        )

        assert damage_sun > damage_clear

    def test_weather_rain_weakens_fire(self) -> None:
        attacker = build_creature_battle_state(types=["fire"], level=50)
        defender = build_creature_battle_state(types=["normal"], level=50)

        damage_rain, _ = calculate_damage(
            attacker,
            defender,
            move_power=80,
            move_type="fire",
            move_category="special",
            weather=Weather.RAIN,
            random_factor=1.0,
        )
        damage_clear, _ = calculate_damage(
            attacker,
            defender,
            move_power=80,
            move_type="fire",
            move_category="special",
            weather=Weather.CLEAR,
            random_factor=1.0,
        )

        assert damage_rain < damage_clear

    def test_super_effective_event(self) -> None:
        attacker = build_creature_battle_state(types=["fire"])
        defender = build_creature_battle_state(types=["grass"])
        _, events = calculate_damage(
            attacker,
            defender,
            move_power=80,
            move_type="fire",
            move_category="physical",
            weather=Weather.CLEAR,
            random_factor=1.0,
        )
        assert any(e.event_type == "super_effective" for e in events)

    def test_not_very_effective_event(self) -> None:
        attacker = build_creature_battle_state(types=["fire"])
        defender = build_creature_battle_state(types=["water"])
        _, events = calculate_damage(
            attacker,
            defender,
            move_power=80,
            move_type="fire",
            move_category="physical",
            weather=Weather.CLEAR,
            random_factor=1.0,
        )
        assert any(e.event_type == "not_very_effective" for e in events)


class TestDamageWithAbilities:
    def test_ability_type_immunity(self) -> None:

        attacker = build_creature_battle_state(types=["ground"])
        defender = build_creature_battle_state(
            types=["flying"],
            ability_slug="levitate",
            ability_effect_type=AbilityEffectType.TYPE_IMMUNITY,
        )
        damage, events = calculate_damage(
            attacker,
            defender,
            move_power=80,
            move_type="ground",
            move_category="physical",
            weather=Weather.CLEAR,
            random_factor=1.0,
        )
        assert damage == 0
        assert any(e.event_type == "immune" and e.data.get("reason") == "ability" for e in events)

    def test_low_hp_type_boost(self) -> None:

        attacker = build_creature_battle_state(
            types=["fire"],
            ability_slug="blaze",
            ability_effect_type=AbilityEffectType.LOW_HP_TYPE_BOOST,
            current_hp=10,
            max_hp=100,
            level=50,
        )
        defender = build_creature_battle_state(types=["normal"], level=50)

        # Patch crit chance to 0 so it never crits (avoids flaky results)
        with patch("src.modules.battles.engine.damage.random.random", return_value=1.0):
            damage_boosted, _ = calculate_damage(
                attacker,
                defender,
                move_power=80,
                move_type="fire",
                move_category="physical",
                weather=Weather.CLEAR,
                random_factor=1.0,
            )

            attacker_full = build_creature_battle_state(
                creature_id=attacker.creature_id,
                owner_character_id=attacker.owner_character_id,
                types=["fire"],
                ability_slug="blaze",
                ability_effect_type=AbilityEffectType.LOW_HP_TYPE_BOOST,
                current_hp=100,
                max_hp=100,
                level=50,
            )
            damage_normal, _ = calculate_damage(
                attacker_full,
                defender,
                move_power=80,
                move_type="fire",
                move_category="physical",
                weather=Weather.CLEAR,
                random_factor=1.0,
            )

        assert damage_boosted > damage_normal
