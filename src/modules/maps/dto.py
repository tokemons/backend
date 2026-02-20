import uuid
from datetime import datetime
from typing import Any

from pydantic import Field, field_validator

from src.core.types.dto import BaseDTO
from src.modules.maps.constants import Weather

SLUG_PATTERN = r"^[a-z0-9-]+$"
COLLISION_VALUES = {0, 1, 2, 3}
MAX_TILE_BATCH = 10000


# ── Map DTOs ──────────────────────────────────────────────


class MapCreateDTO(BaseDTO):
    slug: str = Field(max_length=50, pattern=SLUG_PATTERN)
    name: str = Field(max_length=100)
    description: str | None = None
    tiled_map_path: str = Field(max_length=255)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    default_spawn_x: int = Field(default=0, ge=0)
    default_spawn_y: int = Field(default=0, ge=0)
    weather: Weather = Weather.CLEAR
    access_conditions: dict[str, Any] | None = None


class MapReadDTO(BaseDTO):
    id: uuid.UUID
    slug: str
    name: str
    description: str | None
    tiled_map_path: str
    width: int
    height: int
    default_spawn_x: int
    default_spawn_y: int
    collision_data: list[list[int]] | None
    weather: str
    access_conditions: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class MapUpdateDTO(BaseDTO):
    name: str | None = Field(default=None, max_length=100)
    description: str | None = None
    tiled_map_path: str | None = Field(default=None, max_length=255)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    default_spawn_x: int | None = Field(default=None, ge=0)
    default_spawn_y: int | None = Field(default=None, ge=0)
    weather: Weather | None = None
    access_conditions: dict[str, Any] | None = None


# ── Portal DTOs ───────────────────────────────────────────


class MapPortalCreateDTO(BaseDTO):
    from_x: int = Field(ge=0)
    from_y: int = Field(ge=0)
    width: int = Field(default=1, ge=1)
    height: int = Field(default=1, ge=1)
    to_map_id: uuid.UUID
    to_x: int = Field(ge=0)
    to_y: int = Field(ge=0)
    conditions: dict[str, Any] | None = None
    name: str | None = Field(default=None, max_length=100)
    is_active: bool = True


class MapPortalReadDTO(BaseDTO):
    id: uuid.UUID
    from_map_id: uuid.UUID
    from_x: int
    from_y: int
    width: int
    height: int
    to_map_id: uuid.UUID
    to_x: int
    to_y: int
    conditions: dict[str, Any] | None
    name: str | None
    is_active: bool


class MapPortalUpdateDTO(BaseDTO):
    from_x: int | None = Field(default=None, ge=0)
    from_y: int | None = Field(default=None, ge=0)
    width: int | None = Field(default=None, ge=1)
    height: int | None = Field(default=None, ge=1)
    to_map_id: uuid.UUID | None = None
    to_x: int | None = Field(default=None, ge=0)
    to_y: int | None = Field(default=None, ge=0)
    conditions: dict[str, Any] | None = None
    name: str | None = Field(default=None, max_length=100)
    is_active: bool | None = None


# ── Collision DTOs ────────────────────────────────────────


class CollisionTileUpdateDTO(BaseDTO):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    value: int

    @field_validator("value")
    @classmethod
    def validate_collision_value(cls, v: int) -> int:
        if v not in COLLISION_VALUES:
            msg = f"Collision value must be one of {COLLISION_VALUES}, got {v}"
            raise ValueError(msg)
        return v


class CollisionRegionFillDTO(BaseDTO):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    value: int

    @field_validator("value")
    @classmethod
    def validate_collision_value(cls, v: int) -> int:
        if v not in COLLISION_VALUES:
            msg = f"Collision value must be one of {COLLISION_VALUES}, got {v}"
            raise ValueError(msg)
        return v


class CollisionReplaceDTO(BaseDTO):
    data: list[list[int]]

    @field_validator("data")
    @classmethod
    def validate_collision_values(cls, v: list[list[int]]) -> list[list[int]]:
        for row in v:
            for cell in row:
                if cell not in COLLISION_VALUES:
                    msg = f"Collision value must be one of {COLLISION_VALUES}, got {cell}"
                    raise ValueError(msg)
        return v


class CollisionTileBatchDTO(BaseDTO):
    tiles: list[CollisionTileUpdateDTO]

    @field_validator("tiles")
    @classmethod
    def validate_batch_size(cls, v: list[CollisionTileUpdateDTO]) -> list[CollisionTileUpdateDTO]:
        if len(v) > MAX_TILE_BATCH:
            msg = f"Maximum {MAX_TILE_BATCH} tiles per batch, got {len(v)}"
            raise ValueError(msg)
        return v


# ── Access Conditions ─────────────────────────────────────


class AccessConditionsDTO(BaseDTO):
    required_item: str | None = None
    min_badges: int | None = Field(default=None, ge=0)
    min_level: int | None = Field(default=None, ge=1)


# ── Editor ────────────────────────────────────────────────


class MapEditorDTO(BaseDTO):
    map: MapReadDTO
    portals: list[MapPortalReadDTO]
