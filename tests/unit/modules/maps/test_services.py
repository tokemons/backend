import pytest
from pydantic import ValidationError as PydanticValidationError

from src.core.exceptions import ValidationError
from src.modules.maps.dto import (
    CollisionRegionFillDTO,
    CollisionReplaceDTO,
    CollisionTileBatchDTO,
    CollisionTileUpdateDTO,
    MapCreateDTO,
)
from src.modules.maps.services import MapCollisionService, MapService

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
    def test_in_bounds_origin(self) -> None:
        assert MapService.validate_position(10, 10, 0, 0) is True

    def test_in_bounds_max(self) -> None:
        assert MapService.validate_position(10, 10, 9, 9) is True

    def test_in_bounds_middle(self) -> None:
        assert MapService.validate_position(20, 20, 10, 10) is True

    def test_out_of_bounds_x(self) -> None:
        assert MapService.validate_position(10, 10, 10, 0) is False

    def test_out_of_bounds_y(self) -> None:
        assert MapService.validate_position(10, 10, 0, 10) is False

    def test_out_of_bounds_negative(self) -> None:
        assert MapService.validate_position(10, 10, -1, 0) is False


# ── Collision Dimensions ─────────────────────────────────


class TestCollisionDimensions:
    def test_dimensions_match(self) -> None:
        data = [[0, 0, 0], [0, 0, 0]]
        # Should not raise
        MapCollisionService._validate_dimensions(3, 2, data)

    def test_dimensions_mismatch_rows(self) -> None:
        data = [[0, 0, 0]]
        with pytest.raises(ValidationError, match="2 rows"):
            MapCollisionService._validate_dimensions(3, 2, data)

    def test_dimensions_mismatch_cols(self) -> None:
        data = [[0, 0], [0, 0]]
        with pytest.raises(ValidationError, match="3 columns"):
            MapCollisionService._validate_dimensions(3, 2, data)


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
    """Test portal validation via MapPortalService static methods."""

    def _make_fake_map(self, width: int, height: int) -> object:
        class FakeMap:
            pass

        m = FakeMap()
        m.width = width  # type: ignore[attr-defined]
        m.height = height  # type: ignore[attr-defined]
        return m

    def test_portal_source_in_bounds(self) -> None:
        from src.modules.maps.dto import MapPortalCreateDTO
        from src.modules.maps.services import MapPortalService

        fake_map = self._make_fake_map(20, 20)
        dummy_id = "00000000-0000-0000-0000-000000000001"
        dto = MapPortalCreateDTO(
            from_x=0, from_y=0, width=2, height=2, to_map_id=dummy_id, to_x=0, to_y=0,
        )
        # Should not raise
        MapPortalService._validate_portal_source(fake_map, dto)  # type: ignore[arg-type]

    def test_portal_source_out_of_bounds(self) -> None:
        from src.modules.maps.dto import MapPortalCreateDTO
        from src.modules.maps.services import MapPortalService

        fake_map = self._make_fake_map(10, 10)
        dummy_id = "00000000-0000-0000-0000-000000000001"
        dto = MapPortalCreateDTO(
            from_x=9, from_y=9, width=2, height=2, to_map_id=dummy_id, to_x=0, to_y=0,
        )
        with pytest.raises(ValidationError, match="beyond map bounds"):
            MapPortalService._validate_portal_source(fake_map, dto)  # type: ignore[arg-type]

    def test_portal_dest_in_bounds(self) -> None:
        from src.modules.maps.dto import MapPortalCreateDTO
        from src.modules.maps.services import MapPortalService

        fake_map = self._make_fake_map(20, 20)
        dto = MapPortalCreateDTO(from_x=0, from_y=0, to_map_id="00000000-0000-0000-0000-000000000001", to_x=19, to_y=19)
        # Should not raise
        MapPortalService._validate_portal_dest(fake_map, dto)  # type: ignore[arg-type]

    def test_portal_dest_out_of_bounds(self) -> None:
        from src.modules.maps.dto import MapPortalCreateDTO
        from src.modules.maps.services import MapPortalService

        fake_map = self._make_fake_map(10, 10)
        dto = MapPortalCreateDTO(from_x=0, from_y=0, to_map_id="00000000-0000-0000-0000-000000000001", to_x=10, to_y=10)
        with pytest.raises(ValidationError, match="out of target map bounds"):
            MapPortalService._validate_portal_dest(fake_map, dto)  # type: ignore[arg-type]


# ── Region Fill ──────────────────────────────────────────


class TestRegionFill:
    def test_region_in_bounds(self) -> None:
        region = CollisionRegionFillDTO(x=0, y=0, width=5, height=5, value=1)
        # Should not raise
        MapCollisionService._validate_region_in_bounds(10, 10, region)

    def test_region_out_of_bounds(self) -> None:
        region = CollisionRegionFillDTO(x=8, y=8, width=5, height=5, value=1)
        with pytest.raises(ValidationError, match="beyond map bounds"):
            MapCollisionService._validate_region_in_bounds(10, 10, region)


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
