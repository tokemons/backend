import uuid
from datetime import datetime
from typing import Any

from pydantic import Field, field_validator

from src.core.types.dto import BaseDTO
from src.modules.characters.constants import Direction
from src.modules.npcs.constants import NPCType

SLUG_PATTERN = r"^[a-z0-9-]+$"


# ── NPC DTOs ─────────────────────────────────────────────


class NPCCreateDTO(BaseDTO):
    slug: str = Field(max_length=50, pattern=SLUG_PATTERN)
    name: str = Field(max_length=100)
    npc_type: NPCType = NPCType.GENERIC
    map_id: uuid.UUID
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    sprite_id: str | None = Field(default=None, max_length=100)
    direction: Direction = Direction.DOWN
    is_active: bool = True


class NPCReadDTO(BaseDTO):
    id: uuid.UUID
    slug: str
    name: str
    npc_type: NPCType
    map_id: uuid.UUID
    x: int
    y: int
    sprite_id: str | None
    direction: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class NPCUpdateDTO(BaseDTO):
    slug: str = Field(max_length=50, pattern=SLUG_PATTERN)
    name: str = Field(max_length=100)
    npc_type: NPCType = NPCType.GENERIC
    map_id: uuid.UUID
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    sprite_id: str | None = Field(default=None, max_length=100)
    direction: Direction = Direction.DOWN
    is_active: bool = True


# ── Dialogue Admin Input DTOs ────────────────────────────


class DialogueChoiceInputDTO(BaseDTO):
    to_node_key: str | None = Field(default=None, max_length=50)
    label: str = Field(max_length=200)
    sort_order: int = 0
    action: dict[str, Any] | None = None


class DialogueNodeInputDTO(BaseDTO):
    node_key: str = Field(max_length=50)
    text: str
    is_root: bool = False
    condition: dict[str, Any] | None = None
    sort_order: int = 0
    choices: list[DialogueChoiceInputDTO] = Field(default_factory=list)


class DialogueTreeCreateDTO(BaseDTO):
    nodes: list[DialogueNodeInputDTO] = Field(min_length=1)

    @field_validator("nodes")
    @classmethod
    def validate_unique_node_keys(cls, v: list[DialogueNodeInputDTO]) -> list[DialogueNodeInputDTO]:
        keys = [n.node_key for n in v]
        if len(keys) != len(set(keys)):
            msg = "Duplicate node_key values in dialogue tree"
            raise ValueError(msg)
        return v


# ── Dialogue Flat DTOs (for repository save) ─────────────


class DialogueNodeCreateDTO(BaseDTO):
    npc_id: uuid.UUID
    node_key: str
    text: str
    is_root: bool = False
    condition: dict[str, Any] | None = None
    sort_order: int = 0


class DialogueChoiceCreateDTO(BaseDTO):
    from_node_id: uuid.UUID
    to_node_id: uuid.UUID | None = None
    label: str
    sort_order: int = 0
    action: dict[str, Any] | None = None


# ── Dialogue Read DTOs ───────────────────────────────────


class DialogueChoiceReadDTO(BaseDTO):
    id: uuid.UUID
    from_node_id: uuid.UUID
    to_node_id: uuid.UUID | None
    label: str
    sort_order: int
    action: dict[str, Any] | None


class DialogueNodeReadDTO(BaseDTO):
    id: uuid.UUID
    npc_id: uuid.UUID
    node_key: str
    text: str
    is_root: bool
    condition: dict[str, Any] | None
    sort_order: int
    choices: list[DialogueChoiceReadDTO] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class DialogueTreeReadDTO(BaseDTO):
    npc_id: uuid.UUID
    nodes: list[DialogueNodeReadDTO]


# ── Dialogue Navigation DTOs ─────────────────────────────


class DialogueChoiceResponseDTO(BaseDTO):
    to_node_key: str | None
    label: str
    sort_order: int


class DialogueNodeResponseDTO(BaseDTO):
    node_key: str
    text: str
    choices: list[DialogueChoiceResponseDTO]
