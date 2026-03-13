import uuid
from datetime import datetime
from enum import StrEnum

from src.core.types.dto import BaseDTO
from src.modules.battles.constants import BattleStatus, BattleType


class BattleCreateDTO(BaseDTO):
    initiator_character_id: uuid.UUID
    opponent_character_id: uuid.UUID | None = None
    initiator_creature_id: uuid.UUID
    opponent_creature_id: uuid.UUID
    map_id: uuid.UUID | None = None
    battle_type: BattleType
    started_at: datetime


class BattleReadDTO(BaseDTO):
    id: uuid.UUID
    initiator_character_id: uuid.UUID
    opponent_character_id: uuid.UUID | None
    initiator_creature_id: uuid.UUID
    opponent_creature_id: uuid.UUID
    map_id: uuid.UUID | None
    status: BattleStatus
    winner_character_id: uuid.UUID | None
    battle_type: BattleType
    total_turns: int
    started_at: datetime
    ended_at: datetime | None
    created_at: datetime
    updated_at: datetime


class BattleListDTO(BaseDTO):
    id: uuid.UUID
    battle_type: BattleType
    status: BattleStatus
    winner_character_id: uuid.UUID | None
    total_turns: int
    started_at: datetime
    ended_at: datetime | None


class BattleTurnCreateDTO(BaseDTO):
    battle_id: uuid.UUID
    turn_number: int
    initiator_action: str
    opponent_action: str
    initiator_move_id: uuid.UUID | None = None
    opponent_move_id: uuid.UUID | None = None
    events: list[dict[str, object]] = []  # noqa: RUF012


class BattleTurnReadDTO(BaseDTO):
    id: uuid.UUID
    battle_id: uuid.UUID
    turn_number: int
    initiator_action: str
    opponent_action: str
    initiator_move_id: uuid.UUID | None
    opponent_move_id: uuid.UUID | None
    events: list[dict[str, object]]
    created_at: datetime


class SubmitActionDTO(BaseDTO):
    action: str
    move_id: uuid.UUID | None = None
    move_power: int | None = None
    move_type: str | None = None
    move_category: str | None = None


class BattleStartRequestDTO(BaseDTO):
    initiator_creature_id: uuid.UUID
    opponent_creature_id: uuid.UUID
    battle_type: BattleType
    opponent_character_id: uuid.UUID | None = None
    map_id: uuid.UUID | None = None


class ActionStatus(StrEnum):
    WAITING = "waiting"
    RESOLVED = "resolved"


class TurnResultDTO(BaseDTO):
    turn_number: int
    events: list[dict[str, object]]
    battle_ended: bool
    winner_character_id: uuid.UUID | None = None


class BattleActionResponseDTO(BaseDTO):
    status: ActionStatus
    turn_result: TurnResultDTO | None = None


class EscapeResultDTO(BaseDTO):
    success: bool
    escape_chance: float


# ── Battle State (WS push + REST fallback) ──


class MoveSlotDTO(BaseDTO):
    move_id: uuid.UUID
    name: str
    move_type: str
    category: str
    power: int | None
    current_pp: int
    max_pp: int


class CreatureBattleViewDTO(BaseDTO):
    creature_id: uuid.UUID
    species_id: uuid.UUID
    level: int
    current_hp: int
    max_hp: int
    types: list[str]
    status_effect: str | None = None
    moves: list[MoveSlotDTO] | None = None  # None = hidden (opponent view)


class BattleStateDTO(BaseDTO):
    battle_id: uuid.UUID
    status: BattleStatus
    battle_type: BattleType
    weather: str
    turn_number: int
    your_creature: CreatureBattleViewDTO
    opponent_creature: CreatureBattleViewDTO
    entry_events: list[dict[str, object]] | None = None
