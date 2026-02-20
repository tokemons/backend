import uuid
from datetime import UTC, datetime
from typing import Any

from src.modules.maps.dto import MapCreateDTO, MapPortalCreateDTO, MapReadDTO

MAP_DEFAULTS: dict[str, Any] = {
    "slug": "pallet-town",
    "name": "Pallet Town",
    "tiled_map_path": "maps/pallet-town.tmx",
    "width": 20,
    "height": 20,
    "default_spawn_x": 10,
    "default_spawn_y": 10,
    "weather": "clear",
}


def build_map_payload(**overrides: Any) -> dict[str, Any]:
    defaults = {**MAP_DEFAULTS}
    defaults.update(overrides)
    return defaults


def build_map_create_dto(**overrides: Any) -> MapCreateDTO:
    defaults = {**MAP_DEFAULTS}
    defaults.update(overrides)
    return MapCreateDTO(**defaults)


def build_map_read_dto(**overrides: Any) -> MapReadDTO:
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        **MAP_DEFAULTS,
        "description": None,
        "collision_data": None,
        "access_conditions": None,
        "created_at": datetime.now(tz=UTC),
        "updated_at": datetime.now(tz=UTC),
    }
    defaults.update(overrides)
    return MapReadDTO(**defaults)


def build_portal_payload(**overrides: Any) -> dict[str, Any]:
    defaults: dict[str, Any] = {
        "from_x": 0,
        "from_y": 0,
        "width": 1,
        "height": 1,
        "to_map_id": str(uuid.uuid4()),
        "to_x": 5,
        "to_y": 5,
        "is_active": True,
    }
    defaults.update(overrides)
    return defaults


def build_portal_create_dto(**overrides: Any) -> MapPortalCreateDTO:
    defaults: dict[str, Any] = {
        "from_x": 0,
        "from_y": 0,
        "width": 1,
        "height": 1,
        "to_map_id": uuid.uuid4(),
        "to_x": 5,
        "to_y": 5,
        "is_active": True,
    }
    defaults.update(overrides)
    return MapPortalCreateDTO(**defaults)
