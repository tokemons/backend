from __future__ import annotations

from unittest.mock import patch

from src.modules.battles.constants import StatusEffect
from src.modules.battles.engine.status import (
    apply_status_effect,
    can_apply_status,
    process_status_end_of_turn,
    process_status_start_of_turn,
)
from tests.factories.battles import build_creature_battle_state


class TestCanApplyStatus:
    def test_can_apply_to_healthy_creature(self) -> None:
        creature = build_creature_battle_state()
        assert can_apply_status(creature, StatusEffect.POISON) is True

    def test_cannot_apply_if_already_has_status(self) -> None:
        creature = build_creature_battle_state(status_effect=StatusEffect.BURN)
        assert can_apply_status(creature, StatusEffect.POISON) is False

    def test_cannot_apply_to_fainted(self) -> None:
        creature = build_creature_battle_state(is_fainted=True)
        assert can_apply_status(creature, StatusEffect.POISON) is False


class TestApplyStatusEffect:
    def test_apply_poison(self) -> None:
        creature = build_creature_battle_state()
        event = apply_status_effect(creature, StatusEffect.POISON)
        assert creature.status_effect == StatusEffect.POISON
        assert creature.status_turns == 0
        assert event is not None
        assert event.event_type == "status_applied"

    def test_apply_fails_if_already_has_status(self) -> None:
        creature = build_creature_battle_state(status_effect=StatusEffect.BURN)
        event = apply_status_effect(creature, StatusEffect.POISON)
        assert event is None
        assert creature.status_effect == StatusEffect.BURN


class TestProcessStatusStartOfTurn:
    def test_no_status_can_act(self) -> None:
        creature = build_creature_battle_state()
        can_act, events = process_status_start_of_turn(creature)
        assert can_act is True
        assert events == []

    def test_paralysis_can_skip(self) -> None:
        creature = build_creature_battle_state(status_effect=StatusEffect.PARALYSIS)
        with patch("src.modules.battles.engine.status.random.random", return_value=0.1):
            can_act, events = process_status_start_of_turn(creature)
        assert can_act is False
        assert any(e.event_type == "status_prevent_action" for e in events)

    def test_paralysis_can_act(self) -> None:
        creature = build_creature_battle_state(status_effect=StatusEffect.PARALYSIS)
        with patch("src.modules.battles.engine.status.random.random", return_value=0.9):
            can_act, _events = process_status_start_of_turn(creature)
        assert can_act is True

    def test_sleep_prevents_action(self) -> None:
        creature = build_creature_battle_state(status_effect=StatusEffect.SLEEP)
        with patch("src.modules.battles.engine.status.random.random", return_value=0.9):
            can_act, _events = process_status_start_of_turn(creature)
        assert can_act is False

    def test_sleep_wakes_after_max_turns(self) -> None:
        creature = build_creature_battle_state(
            status_effect=StatusEffect.SLEEP,
            status_turns=3,  # Will become 4 after increment
        )
        can_act, events = process_status_start_of_turn(creature)
        assert can_act is True
        assert creature.status_effect is None
        assert any(e.event_type == "status_cured" for e in events)

    def test_freeze_can_thaw(self) -> None:
        creature = build_creature_battle_state(status_effect=StatusEffect.FREEZE)
        with patch("src.modules.battles.engine.status.random.random", return_value=0.1):
            can_act, _events = process_status_start_of_turn(creature)
        assert can_act is True
        assert creature.status_effect is None

    def test_freeze_stays_frozen(self) -> None:
        creature = build_creature_battle_state(status_effect=StatusEffect.FREEZE)
        with patch("src.modules.battles.engine.status.random.random", return_value=0.9):
            can_act, _events = process_status_start_of_turn(creature)
        assert can_act is False
        assert creature.status_effect == StatusEffect.FREEZE


class TestProcessStatusEndOfTurn:
    def test_poison_damage(self) -> None:
        creature = build_creature_battle_state(
            current_hp=100,
            max_hp=100,
            status_effect=StatusEffect.POISON,
        )
        events = process_status_end_of_turn(creature)
        assert creature.current_hp == 88  # 100 - 12 (12.5%)
        assert any(e.event_type == "status_damage" for e in events)

    def test_burn_damage(self) -> None:
        creature = build_creature_battle_state(
            current_hp=100,
            max_hp=100,
            status_effect=StatusEffect.BURN,
        )
        events = process_status_end_of_turn(creature)
        assert creature.current_hp == 94  # 100 - 6 (6.25%)
        assert any(e.event_type == "status_damage" for e in events)

    def test_poison_can_faint(self) -> None:
        creature = build_creature_battle_state(
            current_hp=1,
            max_hp=100,
            status_effect=StatusEffect.POISON,
        )
        events = process_status_end_of_turn(creature)
        assert creature.current_hp == 0
        assert creature.is_fainted is True
        assert any(e.event_type == "faint" for e in events)

    def test_no_damage_when_fainted(self) -> None:
        creature = build_creature_battle_state(
            current_hp=0,
            max_hp=100,
            status_effect=StatusEffect.POISON,
            is_fainted=True,
        )
        events = process_status_end_of_turn(creature)
        assert events == []

    def test_no_damage_without_status(self) -> None:
        creature = build_creature_battle_state(current_hp=100, max_hp=100)
        events = process_status_end_of_turn(creature)
        assert events == []

    def test_burn_faint(self) -> None:
        """Burn damage causing HP to reach 0 should faint the creature."""
        creature = build_creature_battle_state(
            current_hp=1,
            max_hp=100,
            status_effect=StatusEffect.BURN,
        )
        events = process_status_end_of_turn(creature)
        assert creature.current_hp == 0
        assert creature.is_fainted is True
        assert any(e.event_type == "faint" and e.data.get("cause") == "burn" for e in events)
        assert any(e.event_type == "status_damage" for e in events)
