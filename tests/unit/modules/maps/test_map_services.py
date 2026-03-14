import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.modules.maps import services
from src.modules.maps.dto import MapUpdateDTO
from src.modules.maps.models import Map
from tests.factories.maps import build_map_create_dto, build_map_read_dto

_PATCH_MAP_REPO = "src.modules.maps.services.MapRepository"

_MAP_DEFAULTS: dict[str, object] = {
    "id": uuid.uuid4(),
    "slug": "pallet-town",
    "name": "Pallet Town",
    "tiled_map_path": "maps/pallet.tmx",
    "width": 20,
    "height": 20,
    "default_spawn_x": 10,
    "default_spawn_y": 10,
    "collision_data": None,
    "weather": "clear",
    "is_default": False,
}


def _make_map(**kwargs: object) -> Map:
    defaults = {**_MAP_DEFAULTS}
    defaults.update(kwargs)
    return Map(**defaults)


class TestMapCRUDServices:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.map_repo = AsyncMock()

    # ── Create ────────────────────────────────────────────

    async def test_create_map_success(self) -> None:
        self.map_repo.get_by_slug.return_value = None
        expected = build_map_read_dto()
        self.map_repo.save.return_value = expected

        data = build_map_create_dto()
        with patch(_PATCH_MAP_REPO, return_value=self.map_repo):
            result = await services.create_map(self.session, data)

        assert result == expected
        self.map_repo.save.assert_awaited_once_with(data)

    async def test_create_map_duplicate_slug(self) -> None:
        self.map_repo.get_by_slug.return_value = Map(slug="pallet-town")

        data = build_map_create_dto()
        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            pytest.raises(ConflictError, match="slug"),
        ):
            await services.create_map(self.session, data)

    async def test_create_map_spawn_out_of_bounds(self) -> None:
        self.map_repo.get_by_slug.return_value = None

        data = build_map_create_dto(width=10, height=10, default_spawn_x=10, default_spawn_y=5)
        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            pytest.raises(ValidationError, match="Spawn position"),
        ):
            await services.create_map(self.session, data)

    async def test_create_map_spawn_valid(self) -> None:
        """Lines 44-45: create_map with valid spawn position succeeds."""
        self.map_repo.get_by_slug.return_value = None
        expected = build_map_read_dto()
        self.map_repo.save.return_value = expected

        data = build_map_create_dto(width=20, height=20, default_spawn_x=10, default_spawn_y=10)
        with patch(_PATCH_MAP_REPO, return_value=self.map_repo):
            result = await services.create_map(self.session, data)

        assert result == expected

    # ── Get ───────────────────────────────────────────────

    async def test_get_map_by_id_not_found(self) -> None:
        self.map_repo.get_by_id_or_raise.side_effect = NotFoundError("Map not found")

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            pytest.raises(NotFoundError),
        ):
            await services.get_map_by_id(self.session, uuid.uuid4())

    async def test_get_map_by_slug_success(self) -> None:
        """Line 103: get_map_by_slug success path."""

        instance = _make_map(
            slug="pallet-town",
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self.map_repo.get_by_slug.return_value = instance

        with patch(_PATCH_MAP_REPO, return_value=self.map_repo):
            result = await services.get_map_by_slug(self.session, "pallet-town")

        assert result.slug == "pallet-town"

    async def test_get_map_by_slug_not_found(self) -> None:
        self.map_repo.get_by_slug.return_value = None

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            pytest.raises(NotFoundError, match="slug"),
        ):
            await services.get_map_by_slug(self.session, "nonexistent")

    # ── Update ────────────────────────────────────────────

    async def test_update_map_dimension_change_clears_collision(self) -> None:
        instance = _make_map(
            width=20,
            height=20,
            collision_data=[[0] * 20 for _ in range(20)],
        )
        self.map_repo.get_by_id_or_raise.return_value = instance
        updated = build_map_read_dto(width=30, height=30, collision_data=None)
        self.map_repo.save.return_value = updated

        data = MapUpdateDTO(width=30, height=30)
        with patch(_PATCH_MAP_REPO, return_value=self.map_repo):
            result = await services.update_map(self.session, instance.id, data)

        assert result.collision_data is None
        assert instance.collision_data is None

    async def test_update_map_spawn_invalid_after_resize(self) -> None:
        instance = _make_map(
            width=20,
            height=20,
            default_spawn_x=15,
            default_spawn_y=15,
        )
        self.map_repo.get_by_id_or_raise.return_value = instance

        data = MapUpdateDTO(width=10, height=10)
        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            pytest.raises(ValidationError, match="Spawn position"),
        ):
            await services.update_map(self.session, instance.id, data)

    # ── Delete ────────────────────────────────────────────

    async def test_delete_map_not_found(self) -> None:
        self.map_repo.get_by_id_or_raise.side_effect = NotFoundError("Map not found")

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            pytest.raises(NotFoundError),
        ):
            await services.delete_map(self.session, uuid.uuid4())
