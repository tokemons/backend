import uuid

import pytest
from pydantic import ValidationError

from src.modules.maps.dto import CollisionRegionFillDTO, MapCreateDTO, MapPortalCreateDTO


class TestMapCreateDTO:
    def test_map_create_width_zero_rejected(self) -> None:
        with pytest.raises(ValidationError):
            MapCreateDTO(
                slug="test",
                name="Test",
                tiled_map_path="maps/test.tmx",
                width=0,
                height=10,
            )

    def test_map_create_negative_spawn_rejected(self) -> None:
        with pytest.raises(ValidationError):
            MapCreateDTO(
                slug="test",
                name="Test",
                tiled_map_path="maps/test.tmx",
                width=10,
                height=10,
                default_spawn_x=-1,
            )


class TestMapPortalCreateDTO:
    def test_portal_create_width_zero_rejected(self) -> None:

        with pytest.raises(ValidationError):
            MapPortalCreateDTO(
                from_x=0,
                from_y=0,
                width=0,
                height=1,
                to_map_id=uuid.uuid4(),
                to_x=5,
                to_y=5,
            )


class TestCollisionRegionFillDTO:
    @pytest.mark.parametrize(
        "value",
        [4, 5, -1, 100],
        ids=["four", "five", "negative", "large"],
    )
    def test_collision_region_fill_invalid_value(self, value: int) -> None:
        with pytest.raises(ValidationError, match="Collision value"):
            CollisionRegionFillDTO(x=0, y=0, width=1, height=1, value=value)
