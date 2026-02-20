import uuid
from datetime import datetime

from pydantic import Field

from src.core.types.dto import BaseDTO


class PlayerCharacterCreateDTO(BaseDTO):
    display_name: str = Field(max_length=50)


class PlayerCharacterReadDTO(BaseDTO):
    id: uuid.UUID
    user_id: str
    display_name: str
    current_map_id: uuid.UUID | None
    x: int
    y: int
    direction: str
    last_active_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PlayerCharacterUpdateDTO(BaseDTO):
    display_name: str | None = Field(default=None, max_length=50)
    direction: str | None = None


class PlayerCharacterPublicDTO(BaseDTO):
    id: uuid.UUID
    display_name: str
    current_map_id: uuid.UUID | None
    x: int
    y: int
    direction: str


class RebateAccountReadDTO(BaseDTO):
    id: uuid.UUID
    character_id: uuid.UUID
    rebate_credits: int
    total_failed_catches: int
    last_failed_catch_at: datetime | None
    created_at: datetime
    updated_at: datetime
