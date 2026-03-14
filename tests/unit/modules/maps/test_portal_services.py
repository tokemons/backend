import uuid
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import NotFoundError, ValidationError
from src.modules.maps import services
from src.modules.maps.dto import MapPortalUpdateDTO
from src.modules.maps.models import Map, MapPortal
from tests.factories.maps import build_portal_create_dto

_PATCH_MAP_REPO = "src.modules.maps.services.MapRepository"
_PATCH_PORTAL_REPO = "src.modules.maps.services.MapPortalRepository"


def _make_map(width: int = 20, height: int = 20, **kwargs: object) -> Map:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "slug": "test-map",
        "name": "Test Map",
        "tiled_map_path": "maps/test.tmx",
        "width": width,
        "height": height,
        "default_spawn_x": 0,
        "default_spawn_y": 0,
        "collision_data": None,
        "weather": "clear",
        "is_default": False,
    }
    defaults.update(kwargs)
    return Map(**defaults)


class TestPortalServices:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.map_repo = AsyncMock()
        self.portal_repo = AsyncMock()

    # ── Create ────────────────────────────────────────────

    async def test_create_portal_success(self) -> None:
        from_map = _make_map(width=20, height=20)
        to_map = _make_map(width=20, height=20)

        self.map_repo.get_by_id.side_effect = lambda mid: from_map if mid == from_map.id else to_map
        portal_read = AsyncMock()
        self.portal_repo.save.return_value = portal_read

        data = build_portal_create_dto(to_map_id=to_map.id, from_x=0, from_y=0, to_x=5, to_y=5)

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            patch(_PATCH_PORTAL_REPO, return_value=self.portal_repo),
        ):
            result = await services.create_portal(self.session, from_map.id, data)

        assert result is portal_read
        self.portal_repo.save.assert_awaited_once()

    async def test_create_portal_source_map_not_found(self) -> None:
        self.map_repo.get_by_id.return_value = None

        data = build_portal_create_dto()

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            patch(_PATCH_PORTAL_REPO, return_value=self.portal_repo),
            pytest.raises(NotFoundError, match="Source map"),
        ):
            await services.create_portal(self.session, uuid.uuid4(), data)

    async def test_create_portal_source_out_of_bounds(self) -> None:
        from_map = _make_map(width=10, height=10)
        to_map = _make_map(width=20, height=20)

        self.map_repo.get_by_id.side_effect = lambda mid: from_map if mid == from_map.id else to_map

        data = build_portal_create_dto(
            to_map_id=to_map.id,
            from_x=9,
            from_y=9,
            width=2,
            height=2,
        )

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            patch(_PATCH_PORTAL_REPO, return_value=self.portal_repo),
            pytest.raises(ValidationError, match="beyond map bounds"),
        ):
            await services.create_portal(self.session, from_map.id, data)

    async def test_create_portal_dest_out_of_bounds(self) -> None:
        from_map = _make_map(width=20, height=20)
        to_map = _make_map(width=10, height=10)

        self.map_repo.get_by_id.side_effect = lambda mid: from_map if mid == from_map.id else to_map

        data = build_portal_create_dto(
            to_map_id=to_map.id,
            from_x=0,
            from_y=0,
            to_x=10,
            to_y=10,
        )

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            patch(_PATCH_PORTAL_REPO, return_value=self.portal_repo),
            pytest.raises(ValidationError, match="out of target map bounds"),
        ):
            await services.create_portal(self.session, from_map.id, data)

    # ── Get ───────────────────────────────────────────────

    async def test_get_portal_by_id_wrong_map(self) -> None:
        portal = MapPortal(
            id=uuid.uuid4(),
            from_map_id=uuid.uuid4(),
            from_x=0,
            from_y=0,
            to_map_id=uuid.uuid4(),
            to_x=5,
            to_y=5,
        )
        self.portal_repo.get_by_id.return_value = portal
        wrong_map_id = uuid.uuid4()

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            patch(_PATCH_PORTAL_REPO, return_value=self.portal_repo),
            pytest.raises(NotFoundError, match="Portal not found"),
        ):
            await services.get_portal_by_id(self.session, wrong_map_id, portal.id)

    # ── Update ────────────────────────────────────────────

    async def test_update_portal_from_map_not_found(self) -> None:
        """Lines 209-210: update_portal raises NotFoundError when source map not found after apply_update."""
        from_map = _make_map()
        to_map = _make_map()
        portal = MapPortal(
            id=uuid.uuid4(),
            from_map_id=from_map.id,
            from_x=0,
            from_y=0,
            width=1,
            height=1,
            to_map_id=to_map.id,
            to_x=5,
            to_y=5,
        )
        self.portal_repo.get_by_id.return_value = portal

        # to_map found, but from_map lookup returns None
        self.map_repo.get_by_id.side_effect = lambda mid: to_map if mid == to_map.id else None

        data = MapPortalUpdateDTO(to_x=3, to_y=3)

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            patch(_PATCH_PORTAL_REPO, return_value=self.portal_repo),
            pytest.raises(NotFoundError, match="Source map"),
        ):
            await services.update_portal(self.session, from_map.id, portal.id, data)

    async def test_update_portal_change_target_map_not_found(self) -> None:
        from_map = _make_map()
        portal = MapPortal(
            id=uuid.uuid4(),
            from_map_id=from_map.id,
            from_x=0,
            from_y=0,
            width=1,
            height=1,
            to_map_id=uuid.uuid4(),
            to_x=5,
            to_y=5,
        )
        self.portal_repo.get_by_id.return_value = portal

        new_to_map_id = uuid.uuid4()
        self.map_repo.get_by_id.side_effect = lambda mid: None if mid == new_to_map_id else from_map

        data = MapPortalUpdateDTO(to_map_id=new_to_map_id)

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            patch(_PATCH_PORTAL_REPO, return_value=self.portal_repo),
            pytest.raises(NotFoundError, match="Target map"),
        ):
            await services.update_portal(self.session, from_map.id, portal.id, data)

    # ── Delete ────────────────────────────────────────────

    async def test_delete_portal_success(self) -> None:
        """Line 224: delete_portal success path."""
        map_id = uuid.uuid4()
        portal = MapPortal(
            id=uuid.uuid4(),
            from_map_id=map_id,
            from_x=0,
            from_y=0,
            to_map_id=uuid.uuid4(),
            to_x=5,
            to_y=5,
        )
        self.portal_repo.get_by_id.return_value = portal

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            patch(_PATCH_PORTAL_REPO, return_value=self.portal_repo),
        ):
            await services.delete_portal(self.session, map_id, portal.id)

        self.portal_repo.delete.assert_awaited_once_with(portal)

    async def test_delete_portal_wrong_map(self) -> None:
        portal = MapPortal(
            id=uuid.uuid4(),
            from_map_id=uuid.uuid4(),
            from_x=0,
            from_y=0,
            to_map_id=uuid.uuid4(),
            to_x=5,
            to_y=5,
        )
        self.portal_repo.get_by_id.return_value = portal

        with (
            patch(_PATCH_MAP_REPO, return_value=self.map_repo),
            patch(_PATCH_PORTAL_REPO, return_value=self.portal_repo),
            pytest.raises(NotFoundError, match="Portal not found"),
        ):
            await services.delete_portal(self.session, uuid.uuid4(), portal.id)
