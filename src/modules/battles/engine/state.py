from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from src.modules.maps.constants import Weather

if TYPE_CHECKING:
    from uuid import UUID

    from src.modules.battles.constants import BattleAction, BattleType, StatusEffect
    from src.modules.battles.dto import BattleReadDTO
    from src.modules.creature_species.constants import AbilityEffectType


@dataclass
class CreatureBattleState:
    creature_id: UUID
    species_id: UUID
    owner_character_id: UUID
    level: int
    current_hp: int
    max_hp: int
    base_stats: dict[str, int]
    stat_stages: dict[str, int] = field(
        default_factory=lambda: {
            "attack": 0,
            "defense": 0,
            "special_attack": 0,
            "special_defense": 0,
            "speed": 0,
        }
    )
    status_effect: StatusEffect | None = None
    status_turns: int = 0
    ability_slug: str | None = None
    ability_effect_type: AbilityEffectType | None = None
    ability_effect_metadata: dict[str, object] | None = None
    held_item_slug: str | None = None
    types: list[str] = field(default_factory=list)
    is_fainted: bool = False
    focus_sash_used: bool = False


@dataclass
class TurnAction:
    action: BattleAction
    move_id: UUID | None = None
    move_power: int | None = None
    move_type: str | None = None
    move_category: str | None = None  # "physical" / "special"


@dataclass
class BattleSession:
    battle_id: UUID
    battle_type: BattleType
    initiator_id: UUID
    opponent_id: UUID | None
    weather: Weather = Weather.CLEAR
    weather_turns_remaining: int = 0
    turn_number: int = 0
    escape_attempts: int = 0
    initiator_state: CreatureBattleState | None = None
    opponent_state: CreatureBattleState | None = None
    initiator_action: TurnAction | None = None
    opponent_action: TurnAction | None = None


@dataclass
class TurnEvent:
    event_type: str
    source_creature_id: UUID | None = None
    target_creature_id: UUID | None = None
    data: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "event_type": self.event_type,
            "source_creature_id": str(self.source_creature_id) if self.source_creature_id else None,
            "target_creature_id": str(self.target_creature_id) if self.target_creature_id else None,
            "data": self.data,
        }


@dataclass
class TurnResult:
    events: list[TurnEvent] = field(default_factory=list)
    battle_ended: bool = False
    winner_character_id: UUID | None = None


@dataclass
class BattleStartResult:
    battle: BattleReadDTO
    entry_events: list[TurnEvent]
