import uuid
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import ValidationError
from src.modules.maps import services
from src.modules.maps.dto import CollisionRegionFillDTO, CollisionTileUpdateDTO
from src.modules.maps.models import Map

_PATCH_MAP_REPO = "src.modules.maps.services.MapRepository"


def _make_map(
    width: int = 10,
    height: int = 10,
    collision_data: list[list[int]] | None = None,
    **kwargs: object,
) -> Map:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "slug": "test-map",
        "name": "Test Map",
        "tiled_map_path": "maps/test.tmx",
        "width": width,
        "height": height,
        "default_spawn_x": 0,
        "default_spawn_y": 0,
        "collision_data": collision_data,
        "weather": "clear",
        "is_default": False,
    }
    defaults.update(kwargs)
    return Map(**defaults)


class TestCollisionServices:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.map_repo = AsyncMock()

    # ── Replace ───────────────────────────────────────────

    async def test_replace_collision_success(self) -> None:
        instance = _make_map(width=3, height=2)
        self.map_repo.get_by_id_or_raise.return_value = instance

        data = [[0, 0, 0], [1, 1, 1]]

        with patch(_PATCH_MAP_REPO, return_value=self.map_repo):
            await services.replace_collision(self.session, instance.id, data)

        assert instance.collision_data == data
        self.map_repo.save_jsonb.assert_awaited_once_with(instance)

    async def test_replace_collision_invalid_dimensions(self) -> None:
        instance = _make_map(width=3, height=2)
        self.map_repo.get_by_id_or_raise.return_value = instance

        data = [[0, 0]]  # 1 row instead of 2

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            pytest.raises(ValidationError, match="2 rows"),
        ):
            await services.replace_collision(self.session, instance.id, data)

    # ── Update Tiles ──────────────────────────────────────

    async def test_update_tiles_no_collision_data(self) -> None:
        instance = _make_map(collision_data=None)
        self.map_repo.get_by_id_or_raise.return_value = instance

        tiles = [CollisionTileUpdateDTO(x=0, y=0, value=1)]

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            pytest.raises(ValidationError, match="not initialized"),
        ):
            await services.update_tiles(self.session, instance.id, tiles)

    async def test_update_tiles_out_of_bounds(self) -> None:
        collision = [[0] * 5 for _ in range(5)]
        instance = _make_map(width=5, height=5, collision_data=collision)
        self.map_repo.get_by_id_or_raise.return_value = instance

        tiles = [CollisionTileUpdateDTO(x=5, y=0, value=1)]

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            pytest.raises(ValidationError, match="out of map bounds"),
        ):
            await services.update_tiles(self.session, instance.id, tiles)

    # ── Region Fill ───────────────────────────────────────

    async def test_region_fill_no_collision_data(self) -> None:
        instance = _make_map(collision_data=None)
        self.map_repo.get_by_id_or_raise.return_value = instance

        region = CollisionRegionFillDTO(x=0, y=0, width=2, height=2, value=1)

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            pytest.raises(ValidationError, match="not initialized"),
        ):
            await services.region_fill(self.session, instance.id, region)

    async def test_region_fill_out_of_bounds(self) -> None:
        collision = [[0] * 5 for _ in range(5)]
        instance = _make_map(width=5, height=5, collision_data=collision)
        self.map_repo.get_by_id_or_raise.return_value = instance

        region = CollisionRegionFillDTO(x=3, y=3, width=3, height=3, value=1)

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            pytest.raises(ValidationError, match="beyond map bounds"),
        ):
            await services.region_fill(self.session, instance.id, region)
