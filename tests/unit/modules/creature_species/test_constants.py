from src.modules.creature_species.constants import (
    NATURE_MODIFIERS,
    TYPE_EFFECTIVENESS,
    AbilityEffectType,
    CreatureType,
)


class TestCreatureType:
    def test_creature_type_values(self) -> None:
        assert len(CreatureType) == 18

    def test_creature_type_contains_expected(self) -> None:
        expected = {
            "normal",
            "fire",
            "water",
            "grass",
            "electric",
            "ice",
            "fighting",
            "poison",
            "ground",
            "flying",
            "psychic",
            "bug",
            "rock",
            "ghost",
            "dragon",
            "dark",
            "steel",
            "fairy",
        }
        assert {t.value for t in CreatureType} == expected


class TestAbilityEffectType:
    def test_ability_effect_type_count(self) -> None:
        assert len(AbilityEffectType) == 7

    def test_ability_effect_type_values(self) -> None:
        expected = {
            "low_hp_type_boost",
            "type_immunity",
            "on_entry_stat_change",
            "weather_speed_boost",
            "contact_damage",
            "status_immunity",
            "stat_boost",
        }
        assert {t.value for t in AbilityEffectType} == expected


class TestNatureModifiers:
    def test_nature_modifiers_count(self) -> None:
        assert len(NATURE_MODIFIERS) == 25

    def test_nature_modifiers_neutral(self) -> None:
        neutral = [n for n, (b, d) in NATURE_MODIFIERS.items() if b is None and d is None]
        assert len(neutral) == 5
        assert set(neutral) == {"hardy", "docile", "serious", "bashful", "quirky"}

    def test_nature_modifiers_boost_drop(self) -> None:
        boost, drop = NATURE_MODIFIERS["adamant"]
        assert boost == "attack"
        assert drop == "special_attack"


class TestTypeEffectiveness:
    def test_type_effectiveness_super_effective(self) -> None:
        assert TYPE_EFFECTIVENESS[("fire", "grass")] == 2.0

    def test_type_effectiveness_not_very_effective(self) -> None:
        assert TYPE_EFFECTIVENESS[("fire", "water")] == 0.5

    def test_type_effectiveness_immune(self) -> None:
        assert TYPE_EFFECTIVENESS[("normal", "ghost")] == 0.0

    def test_type_effectiveness_neutral_not_stored(self) -> None:
        # Neutral (1.0) entries are not stored in the dict
        assert ("fire", "fighting") not in TYPE_EFFECTIVENESS
