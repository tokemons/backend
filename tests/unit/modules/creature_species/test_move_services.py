import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError
from src.core.types.repositories import PaginatedResult
from src.modules.creature_species import services
from src.modules.creature_species.dto import MoveUpdateDTO
from src.modules.creature_species.models import Move
from tests.factories.moves import build_move_create_dto, build_move_read_dto

_PATCH_MOVE = "src.modules.creature_species.services.MoveRepository"


class TestMoveServices:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.move_repo = AsyncMock()

    async def test_create_move_unique_slug(self) -> None:
        self.move_repo.get_by_slug.return_value = Move(slug="thunderbolt")
        data = build_move_create_dto()
        with (
            patch(_PATCH_MOVE, return_value=self.move_repo),
            pytest.raises(ConflictError, match="slug"),
        ):
            await services.create_move(self.session, data)

    async def test_create_move_success(self) -> None:
        self.move_repo.get_by_slug.return_value = None
        expected = build_move_read_dto()
        self.move_repo.save.return_value = expected

        data = build_move_create_dto()
        with patch(_PATCH_MOVE, return_value=self.move_repo):
            result = await services.create_move(self.session, data)

        assert result == expected
        self.move_repo.save.assert_awaited_once_with(data)

    async def test_get_move_by_id_success(self) -> None:
        """Line 154: get_move_by_id success path."""
        now = datetime.now(tz=UTC)
        move = Move(
            id=uuid.uuid4(),
            slug="thunderbolt",
            name="Thunderbolt",
            description="A strong electric attack.",
            move_type="electric",
            category="special",
            power=90,
            accuracy=100,
            pp=15,
            priority=0,
            effect_type=None,
            effect_chance=None,
            effect_metadata=None,
            created_at=now,
            updated_at=now,
        )
        self.move_repo.get_by_id_or_raise.return_value = move
        with patch(_PATCH_MOVE, return_value=self.move_repo):
            result = await services.get_move_by_id(self.session, move.id)
        assert result.slug == "thunderbolt"
        assert result.name == "Thunderbolt"

    async def test_get_move_by_id_not_found(self) -> None:
        self.move_repo.get_by_id_or_raise.side_effect = NotFoundError("Move not found")
        with (
            patch(_PATCH_MOVE, return_value=self.move_repo),
            pytest.raises(NotFoundError),
        ):
            await services.get_move_by_id(self.session, uuid.uuid4())

    async def test_get_move_by_slug(self) -> None:
        now = datetime.now(tz=UTC)
        move = Move(
            id=uuid.uuid4(),
            slug="thunderbolt",
            name="Thunderbolt",
            description="A strong electric attack.",
            move_type="electric",
            category="special",
            power=90,
            accuracy=100,
            pp=15,
            priority=0,
            effect_type="status_inflict",
            effect_chance=10,
            effect_metadata=None,
            created_at=now,
            updated_at=now,
        )
        self.move_repo.get_by_slug.return_value = move
        with patch(_PATCH_MOVE, return_value=self.move_repo):
            result = await services.get_move_by_slug(self.session, "thunderbolt")
        assert result.slug == "thunderbolt"

    async def test_get_move_by_slug_not_found(self) -> None:
        self.move_repo.get_by_slug.return_value = None
        with (
            patch(_PATCH_MOVE, return_value=self.move_repo),
            pytest.raises(NotFoundError),
        ):
            await services.get_move_by_slug(self.session, "nonexistent")

    async def test_get_moves_paginated(self) -> None:
        items = [build_move_read_dto(slug="thunderbolt"), build_move_read_dto(slug="flamethrower")]
        paginated = PaginatedResult(items=items, total=2)
        self.move_repo.get_paginated.return_value = paginated

        with patch(_PATCH_MOVE, return_value=self.move_repo):
            result = await services.get_moves_paginated(self.session, limit=10, offset=0)

        assert result.total == 2
        assert len(result.items) == 2

    async def test_update_move(self) -> None:
        move = Move(id=uuid.uuid4(), slug="thunderbolt", name="Thunderbolt")
        self.move_repo.get_by_id_or_raise.return_value = move
        updated = build_move_read_dto(name="Thunder Bolt Updated")
        self.move_repo.save.return_value = updated

        data = MoveUpdateDTO(name="Thunder Bolt Updated")
        with patch(_PATCH_MOVE, return_value=self.move_repo):
            result = await services.update_move(self.session, move.id, data)

        assert result.name == "Thunder Bolt Updated"

    async def test_delete_move(self) -> None:
        move = Move(id=uuid.uuid4(), slug="thunderbolt")
        self.move_repo.get_by_id_or_raise.return_value = move

        with patch(_PATCH_MOVE, return_value=self.move_repo):
            await services.delete_move(self.session, move.id)

        self.move_repo.delete.assert_awaited_once_with(move)
