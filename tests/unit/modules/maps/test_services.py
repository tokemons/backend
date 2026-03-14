import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError as PydanticValidationError

from src.core.exceptions import NotFoundError, ValidationError
from src.modules.maps.dto import (
    CollisionRegionFillDTO,
    CollisionReplaceDTO,
    CollisionTileBatchDTO,
    CollisionTileUpdateDTO,
    MapCreateDTO,
    MapPortalCreateDTO,
    MapPortalUpdateDTO,
)
from src.modules.maps.services import (
    _validate_collision_dimensions,
    _validate_portal_destination,
    _validate_portal_source_area,
    _validate_region_in_bounds,
    create_portal,
    delete_map,
    delete_portal,
    get_map_by_id,
    get_map_by_slug,
    get_maps_paginated,
    get_portals_for_map,
    region_fill,
    update_portal,
    update_tiles,
    validate_position,
)

# ── Slug Pattern ──────────────────────────────────────────


class TestSlugPattern:
    def test_valid_slug(self) -> None:
        dto = MapCreateDTO(
            slug="pallet-town",
            name="Pallet Town",
            tiled_map_path="maps/pallet.tmx",
            width=10,
            height=10,
        )
        assert dto.slug == "pallet-town"

    def test_valid_slug_with_numbers(self) -> None:
        dto = MapCreateDTO(
            slug="route-1",
            name="Route 1",
            tiled_map_path="maps/route1.tmx",
            width=10,
            height=10,
        )
        assert dto.slug == "route-1"

    def test_invalid_slug_uppercase(self) -> None:
        with pytest.raises(PydanticValidationError):
            MapCreateDTO(
                slug="Pallet-Town",
                name="Pallet Town",
                tiled_map_path="maps/pallet.tmx",
                width=10,
                height=10,
            )

    def test_invalid_slug_spaces(self) -> None:
        with pytest.raises(PydanticValidationError):
            MapCreateDTO(
                slug="pallet town",
                name="Pallet Town",
                tiled_map_path="maps/pallet.tmx",
                width=10,
                height=10,
            )

    def test_invalid_slug_special_chars(self) -> None:
        with pytest.raises(PydanticValidationError):
            MapCreateDTO(
                slug="pallet_town!",
                name="Pallet Town",
                tiled_map_path="maps/pallet.tmx",
                width=10,
                height=10,
            )


# ── Position Validation ──────────────────────────────────


class TestValidatePosition:
    @pytest.mark.parametrize(
        ("width", "height", "x", "y", "expected"),
        [
            (10, 10, 0, 0, True),
            (10, 10, 9, 9, True),
            (20, 20, 10, 10, True),
            (10, 10, 10, 0, False),
            (10, 10, 0, 10, False),
            (10, 10, -1, 0, False),
        ],
        ids=["origin", "max", "middle", "x_oob", "y_oob", "negative"],
    )
    def test_validate_position(self, width: int, height: int, x: int, y: int, expected: bool) -> None:
        assert validate_position(width, height, x, y) is expected


# ── Collision Dimensions ─────────────────────────────────


class TestCollisionDimensions:
    def test_dimensions_match(self) -> None:
        data = [[0, 0, 0], [0, 0, 0]]
        # Should not raise
        _validate_collision_dimensions(3, 2, data)

    @pytest.mark.parametrize(
        ("width", "height", "data", "match"),
        [
            (3, 2, [[0, 0, 0]], "2 rows"),
            (3, 2, [[0, 0, 0], [0, 0, 0], [0, 0, 0]], "2 rows"),
            (3, 2, [[0, 0], [0, 0]], "3 columns"),
            (3, 2, [[0, 0, 0], [0]], "3 columns"),
        ],
        ids=["too_few_rows", "too_many_rows", "wrong_cols", "uneven_cols"],
    )
    def test_dimensions_mismatch(self, width: int, height: int, data: list[list[int]], match: str) -> None:
        with pytest.raises(ValidationError, match=match):
            _validate_collision_dimensions(width, height, data)


# ── Collision Values ─────────────────────────────────────


class TestCollisionValues:
    def test_valid_values(self) -> None:
        data = [[0, 1, 2, 3]]
        dto = CollisionReplaceDTO(data=data)
        assert dto.data == data

    def test_invalid_value(self) -> None:
        with pytest.raises(PydanticValidationError, match="Collision value"):
            CollisionReplaceDTO(data=[[0, 5]])

    def test_tile_valid_values(self) -> None:
        for v in (0, 1, 2, 3):
            tile = CollisionTileUpdateDTO(x=0, y=0, value=v)
            assert tile.value == v

    def test_tile_invalid_value(self) -> None:
        with pytest.raises(PydanticValidationError, match="Collision value"):
            CollisionTileUpdateDTO(x=0, y=0, value=4)


# ── Portal Bounds ────────────────────────────────────────


class TestPortalBounds:
    """Test portal validation via standalone functions."""

    def _make_fake_map(self, width: int, height: int) -> object:
        class FakeMap:
            pass

        m = FakeMap()
        m.width = width  # type: ignore[attr-defined]
        m.height = height  # type: ignore[attr-defined]
        return m

    @pytest.mark.parametrize(
        ("map_w", "map_h", "from_x", "from_y", "w", "h", "should_raise"),
        [
            (20, 20, 0, 0, 2, 2, False),
            (20, 20, 18, 18, 2, 2, False),
            (10, 10, 9, 9, 2, 2, True),
            (10, 10, 0, 0, 11, 1, True),
        ],
        ids=["in_bounds", "edge", "oob_area", "oob_width"],
    )
    def test_portal_source_area(
        self, map_w: int, map_h: int, from_x: int, from_y: int, w: int, h: int, should_raise: bool
    ) -> None:
        fake_map = self._make_fake_map(map_w, map_h)
        if should_raise:
            with pytest.raises(ValidationError):
                _validate_portal_source_area(fake_map, from_x, from_y, w, h)  # type: ignore[arg-type]
        else:
            _validate_portal_source_area(fake_map, from_x, from_y, w, h)  # type: ignore[arg-type]

    @pytest.mark.parametrize(
        ("map_w", "map_h", "to_x", "to_y", "should_raise"),
        [
            (20, 20, 19, 19, False),
            (20, 20, 0, 0, False),
            (10, 10, 10, 10, True),
            (10, 10, -1, 0, True),
        ],
        ids=["max_valid", "origin", "oob_equal", "oob_negative"],
    )
    def test_portal_destination(self, map_w: int, map_h: int, to_x: int, to_y: int, should_raise: bool) -> None:
        fake_map = self._make_fake_map(map_w, map_h)
        if should_raise:
            with pytest.raises(ValidationError):
                _validate_portal_destination(fake_map, to_x, to_y)  # type: ignore[arg-type]
        else:
            _validate_portal_destination(fake_map, to_x, to_y)  # type: ignore[arg-type]


# ── Region Fill ──────────────────────────────────────────


class TestRegionFill:
    def test_region_in_bounds(self) -> None:
        region = CollisionRegionFillDTO(x=0, y=0, width=5, height=5, value=1)
        # Should not raise
        _validate_region_in_bounds(10, 10, region)

    def test_region_out_of_bounds(self) -> None:
        region = CollisionRegionFillDTO(x=8, y=8, width=5, height=5, value=1)
        with pytest.raises(ValidationError, match="beyond map bounds"):
            _validate_region_in_bounds(10, 10, region)


# ── Tile Batch Limit ────────────────────────────────────


class TestTileBatchLimit:
    def test_within_limit(self) -> None:
        tiles = [CollisionTileUpdateDTO(x=0, y=0, value=0) for _ in range(100)]
        batch = CollisionTileBatchDTO(tiles=tiles)
        assert len(batch.tiles) == 100

    def test_exceeds_limit(self) -> None:
        tiles = [CollisionTileUpdateDTO(x=0, y=0, value=0) for _ in range(10001)]
        with pytest.raises(PydanticValidationError, match="10000"):
            CollisionTileBatchDTO(tiles=tiles)


# ── Async Service Tests ─────────────────────────────────

_PATCH_MAP_REPO = "src.modules.maps.services.MapRepository"
_PATCH_PORTAL_REPO = "src.modules.maps.services.MapPortalRepository"


def _make_map_mock(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "slug": "test-map",
        "name": "Test Map",
        "description": None,
        "tiled_map_path": "maps/test.tmx",
        "width": 20,
        "height": 20,
        "default_spawn_x": 0,
        "default_spawn_y": 0,
        "collision_data": [[0] * 20 for _ in range(20)],
        "weather": "clear",
        "access_conditions": None,
        "created_at": datetime.now(UTC),
        "updated_at": datetime.now(UTC),
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_portal_mock(**kwargs: object) -> MagicMock:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "from_map_id": uuid.uuid4(),
        "from_x": 0,
        "from_y": 0,
        "width": 2,
        "height": 2,
        "to_map_id": uuid.uuid4(),
        "to_x": 5,
        "to_y": 5,
        "conditions": None,
        "name": None,
        "is_active": True,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


# ── TestGetMapById ───────────────────────────────────────


class TestGetMapById:
    @pytest.mark.asyncio
    @patch(_PATCH_MAP_REPO)
    async def test_success(self, mock_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        map_mock = _make_map_mock()
        mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=map_mock)

        result = await get_map_by_id(session, map_mock.id)

        mock_repo_cls.return_value.get_by_id_or_raise.assert_awaited_once_with(map_mock.id, "Map not found")
        assert result.id == map_mock.id
        assert result.slug == "test-map"


# ── TestGetMapBySlug ─────────────────────────────────────


class TestGetMapBySlug:
    @pytest.mark.asyncio
    @patch(_PATCH_MAP_REPO)
    async def test_not_found(self, mock_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        mock_repo_cls.return_value.get_by_slug = AsyncMock(return_value=None)

        with pytest.raises(NotFoundError, match="not found"):
            await get_map_by_slug(session, "nonexistent")


# ── TestGetMapsPaginated ─────────────────────────────────


class TestGetMapsPaginated:
    @pytest.mark.asyncio
    @patch(_PATCH_MAP_REPO)
    async def test_delegates(self, mock_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        expected = MagicMock()
        mock_repo_cls.return_value.get_paginated = AsyncMock(return_value=expected)

        result = await get_maps_paginated(session, limit=10, offset=5)

        mock_repo_cls.return_value.get_paginated.assert_awaited_once_with(limit=10, offset=5)
        assert result is expected


# ── TestDeleteMap ────────────────────────────────────────


class TestDeleteMap:
    @pytest.mark.asyncio
    @patch(_PATCH_MAP_REPO)
    async def test_success(self, mock_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        map_mock = _make_map_mock()
        mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=map_mock)
        mock_repo_cls.return_value.delete = AsyncMock()

        await delete_map(session, map_mock.id)

        mock_repo_cls.return_value.delete.assert_awaited_once_with(map_mock)


# ── TestCreatePortal ─────────────────────────────────────


class TestCreatePortal:
    @pytest.mark.asyncio
    @patch(_PATCH_PORTAL_REPO)
    @patch(_PATCH_MAP_REPO)
    async def test_success(self, mock_map_repo_cls: MagicMock, mock_portal_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        from_map = _make_map_mock()
        to_map = _make_map_mock()
        expected_portal = MagicMock()

        mock_map_repo_cls.return_value.get_by_id = AsyncMock(side_effect=[from_map, to_map])
        mock_portal_repo_cls.return_value.save = AsyncMock(return_value=expected_portal)

        data = MapPortalCreateDTO(
            from_x=0,
            from_y=0,
            width=2,
            height=2,
            to_map_id=to_map.id,
            to_x=5,
            to_y=5,
        )
        result = await create_portal(session, from_map.id, data)

        assert result is expected_portal
        mock_portal_repo_cls.return_value.save.assert_awaited_once()

    @pytest.mark.asyncio
    @patch(_PATCH_PORTAL_REPO)
    @patch(_PATCH_MAP_REPO)
    async def test_target_not_found(self, mock_map_repo_cls: MagicMock, _mock_portal_repo_cls: MagicMock) -> None:  # noqa: PT019
        session = AsyncMock()
        from_map = _make_map_mock()

        mock_map_repo_cls.return_value.get_by_id = AsyncMock(side_effect=[from_map, None])

        data = MapPortalCreateDTO(
            from_x=0,
            from_y=0,
            width=2,
            height=2,
            to_map_id=uuid.uuid4(),
            to_x=5,
            to_y=5,
        )
        with pytest.raises(NotFoundError, match="Target map not found"):
            await create_portal(session, from_map.id, data)

    @pytest.mark.asyncio
    @patch(_PATCH_PORTAL_REPO)
    @patch(_PATCH_MAP_REPO)
    async def test_portal_source_area_exceeds_map_bounds(
        self,
        mock_map_repo_cls: MagicMock,
        _mock_portal_repo_cls: MagicMock,  # noqa: PT019
    ) -> None:
        session = AsyncMock()
        from_map = _make_map_mock(width=10, height=10)
        to_map = _make_map_mock()

        mock_map_repo_cls.return_value.get_by_id = AsyncMock(side_effect=[from_map, to_map])

        data = MapPortalCreateDTO(
            from_x=8,
            from_y=8,
            width=5,
            height=5,
            to_map_id=to_map.id,
            to_x=0,
            to_y=0,
        )
        with pytest.raises(ValidationError, match="Portal source area extends beyond map bounds"):
            await create_portal(session, from_map.id, data)


# ── TestUpdatePortal ─────────────────────────────────────


class TestUpdatePortal:
    @pytest.mark.asyncio
    @patch(_PATCH_PORTAL_REPO)
    @patch(_PATCH_MAP_REPO)
    async def test_success(self, mock_map_repo_cls: MagicMock, mock_portal_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        map_id = uuid.uuid4()
        portal = _make_portal_mock(from_map_id=map_id, from_x=0, from_y=0, width=2, height=2, to_x=5, to_y=5)
        to_map = _make_map_mock()
        from_map = _make_map_mock(id=map_id)
        expected = MagicMock()

        mock_portal_repo_cls.return_value.get_by_id = AsyncMock(return_value=portal)
        mock_map_repo_cls.return_value.get_by_id = AsyncMock(side_effect=[to_map, from_map])
        mock_portal_repo_cls.return_value.save = AsyncMock(return_value=expected)

        data = MapPortalUpdateDTO(to_x=10, to_y=10)
        result = await update_portal(session, map_id, portal.id, data)

        assert result is expected

    @pytest.mark.asyncio
    @patch(_PATCH_PORTAL_REPO)
    @patch(_PATCH_MAP_REPO)
    async def test_target_not_found(self, mock_map_repo_cls: MagicMock, mock_portal_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        map_id = uuid.uuid4()
        portal = _make_portal_mock(from_map_id=map_id)

        mock_portal_repo_cls.return_value.get_by_id = AsyncMock(return_value=portal)
        mock_map_repo_cls.return_value.get_by_id = AsyncMock(return_value=None)

        data = MapPortalUpdateDTO(to_map_id=uuid.uuid4())
        with pytest.raises(NotFoundError, match="Target map not found"):
            await update_portal(session, map_id, portal.id, data)

    @pytest.mark.asyncio
    @patch(_PATCH_PORTAL_REPO)
    @patch(_PATCH_MAP_REPO)
    async def test_portal_not_found(self, _mock_map_repo_cls: MagicMock, mock_portal_repo_cls: MagicMock) -> None:  # noqa: PT019
        session = AsyncMock()
        map_id = uuid.uuid4()

        mock_portal_repo_cls.return_value.get_by_id = AsyncMock(return_value=None)

        data = MapPortalUpdateDTO(to_x=10)
        with pytest.raises(NotFoundError, match="Portal not found"):
            await update_portal(session, map_id, uuid.uuid4(), data)


# ── TestGetPortalsForMap ─────────────────────────────────


class TestGetPortalsForMap:
    @pytest.mark.asyncio
    @patch(_PATCH_PORTAL_REPO)
    async def test_delegates(self, mock_portal_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        map_id = uuid.uuid4()
        expected = MagicMock()
        mock_portal_repo_cls.return_value.get_portals_for_map = AsyncMock(return_value=expected)

        result = await get_portals_for_map(session, map_id, limit=10, offset=5)

        mock_portal_repo_cls.return_value.get_portals_for_map.assert_awaited_once_with(map_id, limit=10, offset=5)
        assert result is expected


# ── TestDeletePortal ─────────────────────────────────────


class TestDeletePortal:
    @pytest.mark.asyncio
    @patch(_PATCH_PORTAL_REPO)
    async def test_not_found_none(self, mock_portal_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        map_id = uuid.uuid4()

        mock_portal_repo_cls.return_value.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(NotFoundError, match="Portal not found"):
            await delete_portal(session, map_id, uuid.uuid4())

    @pytest.mark.asyncio
    @patch(_PATCH_PORTAL_REPO)
    async def test_not_found_map_mismatch(self, mock_portal_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        map_id = uuid.uuid4()
        other_map_id = uuid.uuid4()
        portal = _make_portal_mock(from_map_id=other_map_id)

        mock_portal_repo_cls.return_value.get_by_id = AsyncMock(return_value=portal)

        with pytest.raises(NotFoundError, match="Portal not found"):
            await delete_portal(session, map_id, portal.id)


# ── TestRegionFillService ────────────────────────────────


class TestRegionFillService:
    @pytest.mark.asyncio
    @patch(_PATCH_MAP_REPO)
    async def test_success(self, mock_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        map_mock = _make_map_mock(width=10, height=10, collision_data=[[0] * 10 for _ in range(10)])
        mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=map_mock)
        mock_repo_cls.return_value.save_jsonb = AsyncMock()

        region = CollisionRegionFillDTO(x=0, y=0, width=3, height=3, value=1)
        await region_fill(session, map_mock.id, region)

        mock_repo_cls.return_value.save_jsonb.assert_awaited_once()

    @pytest.mark.asyncio
    @patch(_PATCH_MAP_REPO)
    async def test_collision_not_initialized(self, mock_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        map_mock = _make_map_mock(collision_data=None)
        mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=map_mock)

        region = CollisionRegionFillDTO(x=0, y=0, width=3, height=3, value=1)
        with pytest.raises(ValidationError, match="not initialized"):
            await region_fill(session, map_mock.id, region)


# ── TestUpdateTilesService ───────────────────────────────


class TestUpdateTilesService:
    @pytest.mark.asyncio
    @patch(_PATCH_MAP_REPO)
    async def test_collision_not_initialized(self, mock_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        map_mock = _make_map_mock(collision_data=None)
        mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=map_mock)

        tiles = [CollisionTileUpdateDTO(x=0, y=0, value=1)]
        with pytest.raises(ValidationError, match="not initialized"):
            await update_tiles(session, map_mock.id, tiles)

    @pytest.mark.asyncio
    @patch(_PATCH_MAP_REPO)
    async def test_tile_out_of_bounds(self, mock_repo_cls: MagicMock) -> None:
        session = AsyncMock()
        map_mock = _make_map_mock(width=10, height=10, collision_data=[[0] * 10 for _ in range(10)])
        mock_repo_cls.return_value.get_by_id_or_raise = AsyncMock(return_value=map_mock)

        tiles = [CollisionTileUpdateDTO(x=99, y=99, value=1)]
        with pytest.raises(ValidationError, match="out of map bounds"):
            await update_tiles(session, map_mock.id, tiles)
