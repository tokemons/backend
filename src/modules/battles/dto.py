import uuid
from datetime import datetime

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
