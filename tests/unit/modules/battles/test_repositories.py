import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.modules.battles.dto import BattleListDTO, BattleTurnReadDTO
from src.modules.battles.models import Battle
from src.modules.battles.repositories import BattleRepository, BattleTurnRepository
from tests.mimic.repo_helpers import (
    make_count_result,
    make_scalar_result,
    make_scalars_result,
)


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


class TestBattleRepository:
    async def test_get_active_battle(self, mock_session: AsyncMock) -> None:
        battle = MagicMock(spec=Battle)
        mock_session.execute.return_value = make_scalar_result(battle)

        repo = BattleRepository(mock_session)
        found = await repo.get_active_battle(uuid.uuid4())

        assert found is battle
        mock_session.execute.assert_awaited_once()

    async def test_get_active_battle_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = BattleRepository(mock_session)
        found = await repo.get_active_battle(uuid.uuid4())

        assert found is None

    async def test_get_history_paginated(self, mock_session: AsyncMock) -> None:
        b1 = MagicMock()
        b2 = MagicMock()
        mock_session.execute.side_effect = [
            make_count_result(2),
            make_scalars_result([b1, b2]),
        ]

        repo = BattleRepository(mock_session)
        with patch.object(BattleListDTO, "model_validate", side_effect=lambda x: x):
            result = await repo.get_history_paginated(uuid.uuid4(), limit=10, offset=0)

        assert result.total == 2
        assert len(result.items) == 2
        assert mock_session.execute.await_count == 2

    async def test_get_history_paginated_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_count_result(0),
            make_scalars_result([]),
        ]

        repo = BattleRepository(mock_session)
        with patch.object(BattleListDTO, "model_validate", side_effect=lambda x: x):
            result = await repo.get_history_paginated(uuid.uuid4())

        assert result.total == 0
        assert result.items == []

    async def test_get_by_id_for_character(self, mock_session: AsyncMock) -> None:
        battle = MagicMock(spec=Battle)
        mock_session.execute.return_value = make_scalar_result(battle)

        repo = BattleRepository(mock_session)
        found = await repo.get_by_id_for_character(uuid.uuid4(), uuid.uuid4())

        assert found is battle
        mock_session.execute.assert_awaited_once()

    async def test_get_by_id_for_character_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = BattleRepository(mock_session)
        found = await repo.get_by_id_for_character(uuid.uuid4(), uuid.uuid4())

        assert found is None


class TestBattleTurnRepository:
    async def test_save(self, mock_session: AsyncMock) -> None:
        dto = MagicMock()
        dto.model_dump.return_value = {
            "battle_id": uuid.uuid4(),
            "turn_number": 1,
            "initiator_action": "attack",
            "opponent_action": "attack",
            "initiator_move_id": None,
            "opponent_move_id": None,
            "events": [],
        }

        repo = BattleTurnRepository(mock_session)
        with patch.object(BattleTurnReadDTO, "model_validate", side_effect=lambda x: x):
            await repo.save(dto)

        mock_session.add.assert_called_once()
        mock_session.flush.assert_awaited_once()
        mock_session.refresh.assert_awaited_once()

    async def test_get_turns_for_battle(self, mock_session: AsyncMock) -> None:
        t1 = MagicMock()
        t2 = MagicMock()
        mock_session.execute.return_value = make_scalars_result([t1, t2])

        repo = BattleTurnRepository(mock_session)
        with patch.object(BattleTurnReadDTO, "model_validate", side_effect=lambda x: x):
            turns = await repo.get_turns_for_battle(uuid.uuid4())

        assert len(turns) == 2
        mock_session.execute.assert_awaited_once()

    async def test_get_turns_for_battle_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalars_result([])

        repo = BattleTurnRepository(mock_session)
        with patch.object(BattleTurnReadDTO, "model_validate", side_effect=lambda x: x):
            turns = await repo.get_turns_for_battle(uuid.uuid4())

        assert turns == []
