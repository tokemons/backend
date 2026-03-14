from __future__ import annotations

import uuid
from unittest.mock import patch

from src.modules.battles.constants import BattleAction, BattleType
from src.modules.battles.engine.turn_resolver import (
    calculate_escape_chance,
    determine_turn_order,
    resolve_escape,
    resolve_turn,
)
from src.modules.battles.services.session_manager import BattleSessionManager
from tests.factories.battles import build_battle_session, build_creature_battle_state, build_turn_action


class TestCalculateEscapeChance:
    def test_faster_creature_escapes_easier(self) -> None:
        chance = calculate_escape_chance(player_speed=100, opponent_speed=50, escape_attempts=1)
        assert chance > 0.5

    def test_slower_creature_harder_to_escape(self) -> None:
        chance = calculate_escape_chance(player_speed=30, opponent_speed=100, escape_attempts=1)
        assert chance < 0.5

    def test_multiple_attempts_increase_chance(self) -> None:
        chance1 = calculate_escape_chance(player_speed=50, opponent_speed=100, escape_attempts=1)
        chance5 = calculate_escape_chance(player_speed=50, opponent_speed=100, escape_attempts=5)
        assert chance5 > chance1

    def test_minimum_chance(self) -> None:
        chance = calculate_escape_chance(player_speed=1, opponent_speed=999, escape_attempts=0)
        assert chance >= 0.1

    def test_maximum_chance(self) -> None:
        chance = calculate_escape_chance(player_speed=999, opponent_speed=1, escape_attempts=10)
        assert chance <= 1.0

    def test_zero_opponent_speed(self) -> None:
        chance = calculate_escape_chance(player_speed=50, opponent_speed=0, escape_attempts=0)
        assert chance == 1.0


class TestDetermineTurnOrder:
    def test_faster_goes_first(self) -> None:
        fast = build_creature_battle_state(
            base_stats={
                "attack": 100,
                "defense": 80,
                "special_attack": 90,
                "special_defense": 85,
                "speed": 150,
            }
        )
        slow = build_creature_battle_state(
            base_stats={
                "attack": 100,
                "defense": 80,
                "special_attack": 90,
                "special_defense": 85,
                "speed": 50,
            }
        )
        session = build_battle_session(
            initiator_state=fast,
            opponent_state=slow,
        )
        session.initiator_action = build_turn_action()
        session.opponent_action = build_turn_action()

        first, _, _second, _ = determine_turn_order(session)
        assert first.creature_id == fast.creature_id

    def test_slower_goes_second(self) -> None:
        fast = build_creature_battle_state(
            base_stats={
                "attack": 100,
                "defense": 80,
                "special_attack": 90,
                "special_defense": 85,
                "speed": 150,
            }
        )
        slow = build_creature_battle_state(
            base_stats={
                "attack": 100,
                "defense": 80,
                "special_attack": 90,
                "special_defense": 85,
                "speed": 50,
            }
        )
        session = build_battle_session(
            initiator_state=fast,
            opponent_state=slow,
        )
        session.initiator_action = build_turn_action()
        session.opponent_action = build_turn_action()

        _, _, second, _ = determine_turn_order(session)
        assert second.creature_id == slow.creature_id


class TestResolveTurn:
    def test_basic_attack_deals_damage(self) -> None:
        attacker = build_creature_battle_state(
            types=["fire"],
            level=50,
            current_hp=150,
            max_hp=150,
            base_stats={"attack": 120, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 100},
        )
        defender = build_creature_battle_state(
            types=["normal"],
            level=50,
            current_hp=150,
            max_hp=150,
            base_stats={"attack": 80, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 50},
        )
        session = build_battle_session(
            initiator_state=attacker,
            opponent_state=defender,
            battle_type=BattleType.WILD,
        )
        session.initiator_action = build_turn_action(
            move_power=80,
            move_type="fire",
            move_category="physical",
        )
        session.opponent_action = build_turn_action(
            move_power=40,
            move_type="normal",
            move_category="physical",
        )

        result = resolve_turn(session)
        assert any(e.event_type == "damage" for e in result.events)
        # Both creatures should have taken damage
        total_damage = sum(1 for e in result.events if e.event_type == "damage")
        assert total_damage >= 1

    def test_escape_in_wild_battle(self) -> None:
        runner = build_creature_battle_state(
            base_stats={"attack": 100, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 200},
        )
        opponent = build_creature_battle_state(
            base_stats={"attack": 100, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 10},
        )
        session = build_battle_session(
            initiator_state=runner,
            opponent_state=opponent,
            battle_type=BattleType.WILD,
        )
        session.initiator_action = build_turn_action(action=BattleAction.RUN)
        session.opponent_action = build_turn_action()

        with patch("src.modules.battles.engine.turn_resolver.random.random", return_value=0.01):
            result = resolve_turn(session)

        assert result.battle_ended is True
        assert any(e.event_type == "escape_success" for e in result.events)

    def test_faint_ends_battle(self) -> None:
        attacker = build_creature_battle_state(
            types=["fire"],
            level=100,
            current_hp=999,
            max_hp=999,
            base_stats={"attack": 999, "defense": 999, "special_attack": 999, "special_defense": 999, "speed": 200},
        )
        weak_defender = build_creature_battle_state(
            types=["grass"],
            level=5,
            current_hp=1,
            max_hp=1,
            base_stats={"attack": 10, "defense": 10, "special_attack": 10, "special_defense": 10, "speed": 5},
        )
        session = build_battle_session(
            initiator_state=attacker,
            opponent_state=weak_defender,
            battle_type=BattleType.WILD,
        )
        session.initiator_action = build_turn_action(
            move_power=200,
            move_type="fire",
            move_category="physical",
        )
        session.opponent_action = build_turn_action(
            move_power=10,
            move_type="normal",
            move_category="physical",
        )

        result = resolve_turn(session)
        assert result.battle_ended is True
        assert any(e.event_type == "faint" for e in result.events)
        assert result.winner_character_id == attacker.owner_character_id

    def test_turn_increments(self) -> None:
        session = build_battle_session(battle_type=BattleType.PVP)
        session.initiator_action = build_turn_action()
        session.opponent_action = build_turn_action()

        resolve_turn(session)
        assert session.turn_number == 1


class TestSessionManager:
    def test_create_and_get_session(self) -> None:

        manager = BattleSessionManager()
        battle_session = build_battle_session()
        manager.create_session(battle_session)

        retrieved = manager.get_session(battle_session.battle_id)
        assert retrieved is battle_session

    def test_is_in_battle(self) -> None:

        manager = BattleSessionManager()
        battle_session = build_battle_session()
        manager.create_session(battle_session)

        assert manager.is_in_battle(battle_session.initiator_id) is True
        assert battle_session.opponent_id is not None
        assert manager.is_in_battle(battle_session.opponent_id) is True

    def test_remove_session(self) -> None:

        manager = BattleSessionManager()
        battle_session = build_battle_session()
        manager.create_session(battle_session)
        manager.remove_session(battle_session.battle_id)

        assert manager.get_session(battle_session.battle_id) is None
        assert manager.is_in_battle(battle_session.initiator_id) is False

    def test_get_session_for_character(self) -> None:

        manager = BattleSessionManager()
        battle_session = build_battle_session()
        manager.create_session(battle_session)

        retrieved = manager.get_session_for_character(battle_session.initiator_id)
        assert retrieved is battle_session

    def test_nonexistent_character(self) -> None:

        manager = BattleSessionManager()
        assert manager.is_in_battle(uuid.uuid4()) is False
        assert manager.get_session_for_character(uuid.uuid4()) is None


class TestResolveEscape:
    def test_escape_success(self) -> None:
        """resolve_escape returns True and escape_success event when RNG succeeds."""
        runner = build_creature_battle_state(
            base_stats={"attack": 50, "defense": 50, "special_attack": 50, "special_defense": 50, "speed": 200},
        )
        opponent = build_creature_battle_state(
            base_stats={"attack": 50, "defense": 50, "special_attack": 50, "special_defense": 50, "speed": 10},
        )
        session = build_battle_session(
            initiator_state=runner,
            opponent_state=opponent,
            battle_type=BattleType.WILD,
        )

        with patch("src.modules.battles.engine.turn_resolver.random.random", return_value=0.0):
            escaped, events = resolve_escape(session, runner, opponent)

        assert escaped is True
        assert any(e.event_type == "escape_success" for e in events)
        assert session.escape_attempts == 1

    def test_escape_fail(self) -> None:
        """resolve_escape returns False and escape_failed event when RNG fails."""
        runner = build_creature_battle_state(
            base_stats={"attack": 50, "defense": 50, "special_attack": 50, "special_defense": 50, "speed": 10},
        )
        opponent = build_creature_battle_state(
            base_stats={"attack": 50, "defense": 50, "special_attack": 50, "special_defense": 50, "speed": 200},
        )
        session = build_battle_session(
            initiator_state=runner,
            opponent_state=opponent,
            battle_type=BattleType.WILD,
        )

        with patch("src.modules.battles.engine.turn_resolver.random.random", return_value=0.99):
            escaped, events = resolve_escape(session, runner, opponent)

        assert escaped is False
        assert any(e.event_type == "escape_failed" for e in events)
        assert session.escape_attempts == 1


class TestResolveTurnEdgeCases:
    def test_wild_escape_ends_battle(self) -> None:
        """Successful escape in wild battle ends battle with no winner."""
        runner = build_creature_battle_state(
            base_stats={"attack": 50, "defense": 50, "special_attack": 50, "special_defense": 50, "speed": 200},
        )
        opponent = build_creature_battle_state(
            base_stats={"attack": 50, "defense": 50, "special_attack": 50, "special_defense": 50, "speed": 10},
        )
        session = build_battle_session(
            initiator_state=runner,
            opponent_state=opponent,
            battle_type=BattleType.WILD,
        )
        session.initiator_action = build_turn_action(action=BattleAction.RUN)
        session.opponent_action = build_turn_action()

        with patch("src.modules.battles.engine.turn_resolver.random.random", return_value=0.0):
            result = resolve_turn(session)

        assert result.battle_ended is True
        assert result.winner_character_id is None

    def test_second_fainted_mid_turn(self) -> None:
        """When first attacker KOs second, battle ends without second attacking."""
        strong = build_creature_battle_state(
            types=["fire"],
            level=100,
            current_hp=500,
            max_hp=500,
            base_stats={"attack": 999, "defense": 999, "special_attack": 999, "special_defense": 999, "speed": 200},
        )
        weak = build_creature_battle_state(
            types=["grass"],
            level=5,
            current_hp=1,
            max_hp=1,
            base_stats={"attack": 10, "defense": 10, "special_attack": 10, "special_defense": 10, "speed": 5},
        )
        session = build_battle_session(
            initiator_state=strong,
            opponent_state=weak,
            battle_type=BattleType.PVP,
        )
        session.initiator_action = build_turn_action(move_power=200, move_type="fire", move_category="physical")
        session.opponent_action = build_turn_action(move_power=40, move_type="normal", move_category="physical")

        result = resolve_turn(session)

        assert result.battle_ended is True
        assert result.winner_character_id == strong.owner_character_id
        # Weak creature should be fainted
        assert weak.is_fainted is True

    def test_status_damage_faint(self) -> None:
        """Poison status damage at end-of-turn can cause faint."""
        from src.modules.battles.constants import StatusEffect

        # Poison does max(1, 12.5% of max_hp) = 12 damage.
        # Set HP high enough to survive weak attack but die to poison.
        poisoned = build_creature_battle_state(
            types=["normal"],
            level=50,
            current_hp=10,
            max_hp=100,
            status_effect=StatusEffect.POISON,
            base_stats={"attack": 50, "defense": 200, "special_attack": 50, "special_defense": 200, "speed": 100},
        )
        healthy = build_creature_battle_state(
            types=["normal"],
            level=50,
            current_hp=100,
            max_hp=100,
            base_stats={"attack": 1, "defense": 50, "special_attack": 1, "special_defense": 50, "speed": 1},
        )
        session = build_battle_session(
            initiator_state=poisoned,
            opponent_state=healthy,
            battle_type=BattleType.PVP,
        )
        # Use weakest possible attack to avoid killing the poisoned creature before end-of-turn
        session.initiator_action = build_turn_action(move_power=0, move_type="normal", move_category="physical")
        session.opponent_action = build_turn_action(move_power=0, move_type="normal", move_category="physical")

        result = resolve_turn(session)

        # The poisoned creature should faint from status damage
        assert poisoned.is_fainted is True
        assert result.battle_ended is True
        assert any(e.event_type == "faint" for e in result.events)

    def test_both_fainted_draw(self) -> None:
        """When both creatures faint in end-of-turn, winner_character_id is None (draw)."""
        from src.modules.battles.constants import StatusEffect

        poisoned_1 = build_creature_battle_state(
            types=["normal"],
            level=50,
            current_hp=1,
            max_hp=100,
            status_effect=StatusEffect.POISON,
            base_stats={"attack": 50, "defense": 50, "special_attack": 50, "special_defense": 50, "speed": 100},
        )
        poisoned_2 = build_creature_battle_state(
            types=["normal"],
            level=50,
            current_hp=1,
            max_hp=100,
            status_effect=StatusEffect.POISON,
            base_stats={"attack": 50, "defense": 50, "special_attack": 50, "special_defense": 50, "speed": 99},
        )
        session = build_battle_session(
            initiator_state=poisoned_1,
            opponent_state=poisoned_2,
            battle_type=BattleType.PVP,
        )
        # Use attacks that won't KO (move_power=None means no attack damage)
        session.initiator_action = build_turn_action(move_power=None, move_type=None, move_category=None)
        session.opponent_action = build_turn_action(move_power=None, move_type=None, move_category=None)

        result = resolve_turn(session)

        # Both should faint from poison at end of turn
        assert poisoned_1.is_fainted is True
        assert poisoned_2.is_fainted is True
        assert result.battle_ended is True
        assert result.winner_character_id is None


class TestSpeedTieRandomization:
    def test_speed_tie_initiator_first(self) -> None:
        """On speed tie, random < 0.5 picks initiator first."""
        creature_a = build_creature_battle_state(
            base_stats={"attack": 100, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 100},
        )
        creature_b = build_creature_battle_state(
            base_stats={"attack": 100, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 100},
        )
        session = build_battle_session(
            initiator_state=creature_a,
            opponent_state=creature_b,
        )
        session.initiator_action = build_turn_action()
        session.opponent_action = build_turn_action()

        with patch("src.modules.battles.engine.turn_resolver.random.random", return_value=0.3):
            first, _, second, _ = determine_turn_order(session)

        assert first.creature_id == creature_a.creature_id
        assert second.creature_id == creature_b.creature_id

    def test_speed_tie_opponent_first(self) -> None:
        """On speed tie, random >= 0.5 picks opponent first."""
        creature_a = build_creature_battle_state(
            base_stats={"attack": 100, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 100},
        )
        creature_b = build_creature_battle_state(
            base_stats={"attack": 100, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 100},
        )
        session = build_battle_session(
            initiator_state=creature_a,
            opponent_state=creature_b,
        )
        session.initiator_action = build_turn_action()
        session.opponent_action = build_turn_action()

        with patch("src.modules.battles.engine.turn_resolver.random.random", return_value=0.7):
            first, _, second, _ = determine_turn_order(session)

        assert first.creature_id == creature_b.creature_id
        assert second.creature_id == creature_a.creature_id


class TestMoveIdInDamageEvents:
    def test_damage_event_includes_move_id(self) -> None:
        """Damage events should include move_id as string when present."""
        move_id = uuid.uuid4()
        attacker = build_creature_battle_state(
            types=["fire"],
            level=50,
            current_hp=150,
            max_hp=150,
            base_stats={"attack": 120, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 200},
        )
        defender = build_creature_battle_state(
            types=["normal"],
            level=50,
            current_hp=150,
            max_hp=150,
            base_stats={"attack": 80, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 50},
        )
        session = build_battle_session(
            initiator_state=attacker,
            opponent_state=defender,
            battle_type=BattleType.PVP,
        )
        session.initiator_action = build_turn_action(
            move_id=move_id,
            move_power=80,
            move_type="fire",
            move_category="physical",
        )
        session.opponent_action = build_turn_action(move_power=None, move_type=None, move_category=None)

        result = resolve_turn(session)

        damage_events = [e for e in result.events if e.event_type == "damage"]
        assert len(damage_events) >= 1
        assert damage_events[0].data["move_id"] == str(move_id)

    def test_damage_event_move_id_none(self) -> None:
        """Damage events should have move_id=None when no move_id is set."""
        attacker = build_creature_battle_state(
            types=["fire"],
            level=50,
            current_hp=150,
            max_hp=150,
            base_stats={"attack": 120, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 200},
        )
        defender = build_creature_battle_state(
            types=["normal"],
            level=50,
            current_hp=150,
            max_hp=150,
            base_stats={"attack": 80, "defense": 80, "special_attack": 90, "special_defense": 85, "speed": 50},
        )
        session = build_battle_session(
            initiator_state=attacker,
            opponent_state=defender,
            battle_type=BattleType.PVP,
        )
        session.initiator_action = build_turn_action(
            move_id=None,
            move_power=80,
            move_type="fire",
            move_category="physical",
        )
        session.opponent_action = build_turn_action(move_power=None, move_type=None, move_category=None)

        result = resolve_turn(session)

        damage_events = [e for e in result.events if e.event_type == "damage"]
        assert len(damage_events) >= 1
        assert damage_events[0].data["move_id"] is None


class TestBattleEndAfterFirstAttacker:
    def test_battle_ends_when_first_attacker_faints_defender(self) -> None:
        """When first attacker KOs defender, battle ends and winner is determined."""
        strong = build_creature_battle_state(
            types=["fire"],
            level=100,
            current_hp=500,
            max_hp=500,
            base_stats={"attack": 999, "defense": 999, "special_attack": 999, "special_defense": 999, "speed": 200},
        )
        weak = build_creature_battle_state(
            types=["grass"],
            level=5,
            current_hp=1,
            max_hp=1,
            base_stats={"attack": 10, "defense": 10, "special_attack": 10, "special_defense": 10, "speed": 5},
        )
        session = build_battle_session(
            initiator_state=strong,
            opponent_state=weak,
            battle_type=BattleType.PVP,
        )
        session.initiator_action = build_turn_action(move_power=200, move_type="fire", move_category="physical")
        session.opponent_action = build_turn_action(move_power=40, move_type="normal", move_category="physical")

        result = resolve_turn(session)

        assert result.battle_ended is True
        assert result.winner_character_id == strong.owner_character_id
        assert weak.is_fainted is True
        # Second attacker should NOT have attacked (no damage from weak)
        damage_events = [e for e in result.events if e.event_type == "damage"]
        # Only one damage event (from strong attacking weak)
        assert all(e.source_creature_id == strong.creature_id for e in damage_events)


class TestWeatherDamageBattleEnd:
    def test_weather_damage_causes_battle_end(self) -> None:
        """Sandstorm weather damage at end of turn can faint a creature and end battle."""
        from src.modules.maps.constants import Weather

        # Fire type not immune to sandstorm, will take weather damage
        low_hp = build_creature_battle_state(
            types=["fire"],
            level=50,
            current_hp=1,
            max_hp=100,
            base_stats={"attack": 50, "defense": 200, "special_attack": 50, "special_defense": 200, "speed": 100},
        )
        # Rock type immune to sandstorm
        rock_creature = build_creature_battle_state(
            types=["rock"],
            level=50,
            current_hp=100,
            max_hp=100,
            base_stats={"attack": 50, "defense": 50, "special_attack": 50, "special_defense": 50, "speed": 99},
        )
        session = build_battle_session(
            initiator_state=low_hp,
            opponent_state=rock_creature,
            battle_type=BattleType.PVP,
        )
        session.weather = Weather.SANDSTORM
        session.weather_turns_remaining = 3

        # Use no-damage attacks so creature survives to weather phase
        session.initiator_action = build_turn_action(move_power=None, move_type=None, move_category=None)
        session.opponent_action = build_turn_action(move_power=None, move_type=None, move_category=None)

        result = resolve_turn(session)

        assert low_hp.is_fainted is True
        assert result.battle_ended is True
        assert result.winner_character_id == rock_creature.owner_character_id
        assert any(e.event_type == "weather_damage" for e in result.events)


class TestCheckEndOfTurnFaintWinner:
    def test_first_fainted_second_wins(self) -> None:
        """When only first is fainted, second's owner_character_id is the winner."""
        from src.modules.battles.engine.turn_resolver import _check_end_of_turn_faint

        first = build_creature_battle_state(is_fainted=True)
        second = build_creature_battle_state(is_fainted=False)
        session = build_battle_session(initiator_state=first, opponent_state=second)

        result = _check_end_of_turn_faint(session, first, second, [])

        assert result is not None
        assert result.battle_ended is True
        assert result.winner_character_id == second.owner_character_id

    def test_second_fainted_first_wins(self) -> None:
        """When only second is fainted, first's owner_character_id is the winner."""
        from src.modules.battles.engine.turn_resolver import _check_end_of_turn_faint

        first = build_creature_battle_state(is_fainted=False)
        second = build_creature_battle_state(is_fainted=True)
        session = build_battle_session(initiator_state=first, opponent_state=second)

        result = _check_end_of_turn_faint(session, first, second, [])

        assert result is not None
        assert result.battle_ended is True
        assert result.winner_character_id == first.owner_character_id

    def test_both_fainted_draw(self) -> None:
        """When both are fainted, winner is None (draw)."""
        from src.modules.battles.engine.turn_resolver import _check_end_of_turn_faint

        first = build_creature_battle_state(is_fainted=True)
        second = build_creature_battle_state(is_fainted=True)
        session = build_battle_session(initiator_state=first, opponent_state=second)

        result = _check_end_of_turn_faint(session, first, second, [])

        assert result is not None
        assert result.battle_ended is True
        assert result.winner_character_id is None

    def test_neither_fainted_returns_none(self) -> None:
        """When neither is fainted, returns None (battle continues)."""
        from src.modules.battles.engine.turn_resolver import _check_end_of_turn_faint

        first = build_creature_battle_state(is_fainted=False)
        second = build_creature_battle_state(is_fainted=False)
        session = build_battle_session(initiator_state=first, opponent_state=second)

        result = _check_end_of_turn_faint(session, first, second, [])

        assert result is None
