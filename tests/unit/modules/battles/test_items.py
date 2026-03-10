from __future__ import annotations

from src.modules.battles.engine.items import (
    check_focus_sash,
    get_held_item_damage_modifier,
    get_held_item_speed_modifier,
    process_held_item_end_of_turn,
    process_life_orb_recoil,
)
from tests.factories.battles import build_creature_battle_state


class TestGetHeldItemDamageModifier:
    def test_choice_band_physical(self) -> None:
        creature = build_creature_battle_state(held_item_slug="choice-band")
        assert get_held_item_damage_modifier(creature, "physical") == 1.5

    def test_choice_band_special_no_boost(self) -> None:
        creature = build_creature_battle_state(held_item_slug="choice-band")
        assert get_held_item_damage_modifier(creature, "special") == 1.0

    def test_choice_specs_special(self) -> None:
        creature = build_creature_battle_state(held_item_slug="choice-specs")
        assert get_held_item_damage_modifier(creature, "special") == 1.5

    def test_life_orb_both(self) -> None:
        creature = build_creature_battle_state(held_item_slug="life-orb")
        assert get_held_item_damage_modifier(creature, "physical") == 1.3
        assert get_held_item_damage_modifier(creature, "special") == 1.3

    def test_no_item(self) -> None:
        creature = build_creature_battle_state(held_item_slug=None)
        assert get_held_item_damage_modifier(creature, "physical") == 1.0


class TestGetHeldItemSpeedModifier:
    def test_choice_scarf(self) -> None:
        creature = build_creature_battle_state(held_item_slug="choice-scarf")
        assert get_held_item_speed_modifier(creature) == 1.5

    def test_no_item(self) -> None:
        creature = build_creature_battle_state(held_item_slug=None)
        assert get_held_item_speed_modifier(creature) == 1.0


class TestProcessHeldItemEndOfTurn:
    def test_leftovers_heal(self) -> None:
        creature = build_creature_battle_state(
            held_item_slug="leftovers",
            current_hp=90,
            max_hp=100,
        )
        events = process_held_item_end_of_turn(creature)
        assert creature.current_hp == 96  # 90 + 6
        assert any(e.event_type == "heal" for e in events)

    def test_leftovers_no_overheal(self) -> None:
        creature = build_creature_battle_state(
            held_item_slug="leftovers",
            current_hp=99,
            max_hp=100,
        )
        process_held_item_end_of_turn(creature)
        assert creature.current_hp == 100

    def test_leftovers_skip_full_hp(self) -> None:
        creature = build_creature_battle_state(
            held_item_slug="leftovers",
            current_hp=100,
            max_hp=100,
        )
        events = process_held_item_end_of_turn(creature)
        assert events == []

    def test_no_item_no_effect(self) -> None:
        creature = build_creature_battle_state(
            held_item_slug=None,
            current_hp=50,
            max_hp=100,
        )
        events = process_held_item_end_of_turn(creature)
        assert events == []


class TestProcessLifeOrbRecoil:
    def test_life_orb_recoil(self) -> None:
        creature = build_creature_battle_state(
            held_item_slug="life-orb",
            current_hp=100,
            max_hp=100,
        )
        events = process_life_orb_recoil(creature, dealt_damage=50)
        assert creature.current_hp == 95  # 100 - 5 (10% of 50)
        assert any(e.event_type == "recoil" for e in events)

    def test_life_orb_can_faint(self) -> None:
        creature = build_creature_battle_state(
            held_item_slug="life-orb",
            current_hp=3,
            max_hp=100,
        )
        events = process_life_orb_recoil(creature, dealt_damage=50)
        assert creature.current_hp == 0
        assert creature.is_fainted is True
        assert any(e.event_type == "faint" for e in events)

    def test_no_recoil_without_life_orb(self) -> None:
        creature = build_creature_battle_state(
            held_item_slug=None,
            current_hp=100,
            max_hp=100,
        )
        events = process_life_orb_recoil(creature, dealt_damage=50)
        assert creature.current_hp == 100
        assert events == []


class TestCheckFocusSash:
    def test_focus_sash_survives_ohko(self) -> None:
        creature = build_creature_battle_state(
            held_item_slug="focus-sash",
            current_hp=100,
            max_hp=100,
            focus_sash_used=False,
        )
        damage, events = check_focus_sash(creature, 200)
        assert damage == 99  # Adjusted to leave 1 HP
        assert creature.focus_sash_used is True
        assert any(e.event_type == "focus_sash" for e in events)

    def test_focus_sash_only_from_full_hp(self) -> None:
        creature = build_creature_battle_state(
            held_item_slug="focus-sash",
            current_hp=90,
            max_hp=100,
            focus_sash_used=False,
        )
        damage, events = check_focus_sash(creature, 200)
        assert damage == 200  # Not adjusted
        assert events == []

    def test_focus_sash_single_use(self) -> None:
        creature = build_creature_battle_state(
            held_item_slug="focus-sash",
            current_hp=100,
            max_hp=100,
            focus_sash_used=True,
        )
        damage, events = check_focus_sash(creature, 200)
        assert damage == 200
        assert events == []

    def test_focus_sash_not_triggered_if_not_ohko(self) -> None:
        creature = build_creature_battle_state(
            held_item_slug="focus-sash",
            current_hp=100,
            max_hp=100,
            focus_sash_used=False,
        )
        damage, events = check_focus_sash(creature, 50)
        assert damage == 50  # Below HP, no trigger
        assert events == []
