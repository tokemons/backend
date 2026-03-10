from __future__ import annotations

import random
from typing import TYPE_CHECKING

from src.modules.battles.constants import BattleAction, BattleType, StatusEffect

if TYPE_CHECKING:
    import uuid

    from src.modules.battles.engine.state import (
        BattleSession,
        CreatureBattleState,
        TurnAction,
        TurnEvent,
        TurnResult,
    )


def calculate_escape_chance(
    player_speed: int,
    opponent_speed: int,
    escape_attempts: int,
) -> float:
    if opponent_speed == 0:
        return 1.0
    chance = (player_speed * 128 / opponent_speed + 30 * escape_attempts) / 256
    return max(0.1, min(1.0, chance))


def _get_effective_speed(
    creature: CreatureBattleState,
    weather: str,
) -> int:
    from src.modules.battles.engine.abilities import get_weather_speed_multiplier
    from src.modules.battles.engine.damage import get_effective_stat
    from src.modules.battles.engine.items import get_held_item_speed_modifier

    speed = get_effective_stat(creature, "speed")

    # Paralysis halves speed
    if creature.status_effect == StatusEffect.PARALYSIS:
        speed = max(1, speed // 2)

    # Item modifier (Choice Scarf)
    speed = int(speed * get_held_item_speed_modifier(creature))

    # Weather ability modifier (Swift Swim, Chlorophyll, etc.)
    speed = int(speed * get_weather_speed_multiplier(creature, weather))

    return max(1, speed)


def determine_turn_order(
    session: BattleSession,
) -> tuple[CreatureBattleState, TurnAction, CreatureBattleState, TurnAction]:
    assert session.initiator_state is not None
    assert session.opponent_state is not None
    assert session.initiator_action is not None
    assert session.opponent_action is not None

    init_speed = _get_effective_speed(session.initiator_state, session.weather.value)
    opp_speed = _get_effective_speed(session.opponent_state, session.weather.value)

    if init_speed > opp_speed:
        return (
            session.initiator_state,
            session.initiator_action,
            session.opponent_state,
            session.opponent_action,
        )
    if opp_speed > init_speed:
        return (
            session.opponent_state,
            session.opponent_action,
            session.initiator_state,
            session.initiator_action,
        )

    # Speed tie: coin flip
    if random.random() < 0.5:
        return (
            session.initiator_state,
            session.initiator_action,
            session.opponent_state,
            session.opponent_action,
        )
    return (
        session.opponent_state,
        session.opponent_action,
        session.initiator_state,
        session.initiator_action,
    )


def resolve_escape(
    session: BattleSession,
    runner: CreatureBattleState,
    opponent: CreatureBattleState,
) -> tuple[bool, list[TurnEvent]]:
    from src.modules.battles.engine.state import TurnEvent

    events: list[TurnEvent] = []
    session.escape_attempts += 1

    runner_speed = _get_effective_speed(runner, session.weather.value)
    opponent_speed = _get_effective_speed(opponent, session.weather.value)

    chance = calculate_escape_chance(runner_speed, opponent_speed, session.escape_attempts)
    escaped = random.random() < chance

    if escaped:
        events.append(
            TurnEvent(
                event_type="escape_success",
                source_creature_id=runner.creature_id,
                data={"escape_chance": chance},
            )
        )
    else:
        events.append(
            TurnEvent(
                event_type="escape_failed",
                source_creature_id=runner.creature_id,
                data={"escape_chance": chance, "attempts": session.escape_attempts},
            )
        )

    return escaped, events


def _resolve_attack(
    attacker: CreatureBattleState,
    defender: CreatureBattleState,
    action: TurnAction,
    weather: str,
) -> list[TurnEvent]:
    from src.modules.battles.engine.damage import calculate_damage
    from src.modules.battles.engine.items import check_focus_sash, process_life_orb_recoil
    from src.modules.battles.engine.state import TurnEvent
    from src.modules.maps.constants import Weather

    events: list[TurnEvent] = []

    if action.move_power is None or action.move_type is None or action.move_category is None:
        return events

    weather_enum = Weather(weather)
    damage, damage_events = calculate_damage(
        attacker=attacker,
        defender=defender,
        move_power=action.move_power,
        move_type=action.move_type,
        move_category=action.move_category,
        weather=weather_enum,
    )
    events.extend(damage_events)

    if damage == 0:
        return events

    # Focus Sash check
    damage, sash_events = check_focus_sash(defender, damage)
    events.extend(sash_events)

    # Apply damage
    defender.current_hp = max(0, defender.current_hp - damage)
    events.append(
        TurnEvent(
            event_type="damage",
            source_creature_id=attacker.creature_id,
            target_creature_id=defender.creature_id,
            data={
                "damage": damage,
                "remaining_hp": defender.current_hp,
                "move_id": str(action.move_id) if action.move_id else None,
            },
        )
    )

    # Check faint
    if defender.current_hp == 0:
        defender.is_fainted = True
        events.append(
            TurnEvent(
                event_type="faint",
                target_creature_id=defender.creature_id,
                data={"cause": "damage"},
            )
        )

    # Life Orb recoil
    if not attacker.is_fainted:
        recoil_events = process_life_orb_recoil(attacker, damage)
        events.extend(recoil_events)

    return events


def resolve_turn(session: BattleSession) -> TurnResult:  # noqa: C901
    from src.modules.battles.engine.items import process_held_item_end_of_turn
    from src.modules.battles.engine.state import TurnResult
    from src.modules.battles.engine.status import process_status_end_of_turn, process_status_start_of_turn
    from src.modules.battles.engine.weather import process_weather_end_of_turn, tick_weather

    assert session.initiator_state is not None
    assert session.opponent_state is not None
    assert session.initiator_action is not None
    assert session.opponent_action is not None

    events: list[TurnEvent] = []
    session.turn_number += 1

    # Check for escape (wild battles only)
    if session.battle_type == BattleType.WILD and session.initiator_action.action == BattleAction.RUN:
        escaped, escape_events = resolve_escape(
            session,
            session.initiator_state,
            session.opponent_state,
        )
        events.extend(escape_events)
        if escaped:
            return TurnResult(
                events=events,
                battle_ended=True,
                winner_character_id=None,
            )

    # Determine turn order
    first, first_action, second, second_action = determine_turn_order(session)

    # --- First attacker ---
    # Status start-of-turn
    first_can_act, first_status_events = process_status_start_of_turn(first)
    events.extend(first_status_events)

    if first_can_act and first_action.action == BattleAction.ATTACK and not first.is_fainted:
        attack_events = _resolve_attack(first, second, first_action, session.weather.value)
        events.extend(attack_events)

    # Check if second is fainted
    if second.is_fainted:
        winner = _get_winner(session, first, second)
        return TurnResult(events=events, battle_ended=True, winner_character_id=winner)

    # --- Second attacker ---
    second_can_act, second_status_events = process_status_start_of_turn(second)
    events.extend(second_status_events)

    if second_can_act and second_action.action == BattleAction.ATTACK and not second.is_fainted:
        attack_events = _resolve_attack(second, first, second_action, session.weather.value)
        events.extend(attack_events)

    # Check if first is fainted
    if first.is_fainted:
        winner = _get_winner(session, second, first)
        return TurnResult(events=events, battle_ended=True, winner_character_id=winner)

    # --- End of turn effects ---
    # Status damage (poison, burn) — functions handle fainted creatures internally
    events.extend(process_status_end_of_turn(first))
    events.extend(process_status_end_of_turn(second))

    # Check faints after status damage (mutation through function calls)
    end_result = _check_end_of_turn_faint(session, first, second, events)
    if end_result is not None:
        return end_result

    # Weather damage — functions handle fainted creatures internally
    events.extend(process_weather_end_of_turn(first, session.weather))
    events.extend(process_weather_end_of_turn(second, session.weather))

    # Check faints after weather
    end_result = _check_end_of_turn_faint(session, first, second, events)
    if end_result is not None:
        return end_result

    # Weather tick
    weather_tick_events = tick_weather(session)
    events.extend(weather_tick_events)

    # Held item effects (Leftovers, etc.)
    for creature in (first, second):
        if not creature.is_fainted:
            item_events = process_held_item_end_of_turn(creature)
            events.extend(item_events)

    # Clear actions for next turn
    session.initiator_action = None
    session.opponent_action = None

    return TurnResult(events=events, battle_ended=False)


def _get_winner(
    _session: BattleSession,
    alive: CreatureBattleState,
    fainted: CreatureBattleState,  # noqa: ARG001
) -> uuid.UUID | None:

    return alive.owner_character_id


def _check_end_of_turn_faint(
    session: BattleSession,  # noqa: ARG001
    first: CreatureBattleState,
    second: CreatureBattleState,
    events: list[TurnEvent],
) -> TurnResult | None:
    """Check if either creature fainted during end-of-turn effects.

    Returns TurnResult if battle ended, None otherwise.
    Separate function so mypy doesn't narrow is_fainted across mutation boundaries.
    """
    from src.modules.battles.engine.state import TurnResult

    if not first.is_fainted and not second.is_fainted:
        return None

    winner: uuid.UUID | None = None
    if first.is_fainted and not second.is_fainted:
        winner = second.owner_character_id
    elif second.is_fainted and not first.is_fainted:
        winner = first.owner_character_id

    return TurnResult(events=events, battle_ended=True, winner_character_id=winner)
