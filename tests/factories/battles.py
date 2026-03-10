from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from src.modules.battles.constants import BattleAction, BattleType
from src.modules.battles.engine.state import (
    BattleSession,
    CreatureBattleState,
    TurnAction,
)
from src.modules.maps.constants import Weather

if TYPE_CHECKING:
    pass

CREATURE_STATE_DEFAULTS: dict[str, Any] = {
    "creature_id": uuid.uuid4(),
    "species_id": uuid.uuid4(),
    "owner_character_id": uuid.uuid4(),
    "level": 50,
    "current_hp": 150,
    "max_hp": 150,
    "base_stats": {
        "attack": 100,
        "defense": 80,
        "special_attack": 90,
        "special_defense": 85,
        "speed": 95,
    },
    "stat_stages": {
        "attack": 0,
        "defense": 0,
        "special_attack": 0,
        "special_defense": 0,
        "speed": 0,
    },
    "status_effect": None,
    "status_turns": 0,
    "ability_slug": None,
    "ability_effect_type": None,
    "ability_effect_metadata": None,
    "held_item_slug": None,
    "types": ["fire"],
    "is_fainted": False,
    "focus_sash_used": False,
}


def build_creature_battle_state(**overrides: Any) -> CreatureBattleState:
    defaults = {**CREATURE_STATE_DEFAULTS}
    # Generate unique UUIDs for each call if not overridden
    if "creature_id" not in overrides:
        defaults["creature_id"] = uuid.uuid4()
    if "species_id" not in overrides:
        defaults["species_id"] = uuid.uuid4()
    if "owner_character_id" not in overrides:
        defaults["owner_character_id"] = uuid.uuid4()
    defaults.update(overrides)
    # Deep copy mutable defaults
    defaults["base_stats"] = {**defaults["base_stats"]}
    defaults["stat_stages"] = {**defaults["stat_stages"]}
    defaults["types"] = list(defaults["types"])
    return CreatureBattleState(**defaults)


def build_battle_session(**overrides: Any) -> BattleSession:
    init_state = overrides.pop("initiator_state", None) or build_creature_battle_state()
    opp_state = overrides.pop("opponent_state", None) or build_creature_battle_state()

    defaults: dict[str, Any] = {
        "battle_id": uuid.uuid4(),
        "battle_type": BattleType.WILD,
        "initiator_id": init_state.owner_character_id,
        "opponent_id": opp_state.owner_character_id,
        "weather": Weather.CLEAR,
        "weather_turns_remaining": 0,
        "turn_number": 0,
        "escape_attempts": 0,
        "initiator_state": init_state,
        "opponent_state": opp_state,
        "initiator_action": None,
        "opponent_action": None,
    }
    defaults.update(overrides)
    return BattleSession(**defaults)


def build_turn_action(**overrides: Any) -> TurnAction:
    defaults: dict[str, Any] = {
        "action": BattleAction.ATTACK,
        "move_id": None,
        "move_power": 80,
        "move_type": "fire",
        "move_category": "physical",
    }
    defaults.update(overrides)
    return TurnAction(**defaults)
