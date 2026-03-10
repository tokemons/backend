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
from src.modules.maps.services import (
    _validate_collision_dimensions,
    _validate_portal_destination,
    _validate_portal_source_area,
    _validate_region_in_bounds,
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
