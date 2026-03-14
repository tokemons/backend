import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.modules.player_creatures.repositories import (
    CreatureMoveRepository,
    CreatureUnlockedMoveRepository,
    PartySlotRepository,
    PlayerCreatureRepository,
)
from tests.mimic.repo_helpers import make_count_result, make_scalar_result, make_scalars_result


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


def _make_player_creature_mock() -> MagicMock:
    now = datetime.now(UTC)
    return MagicMock(
        id=uuid.uuid4(),
        owner_character_id=uuid.uuid4(),
        species_id=uuid.uuid4(),
        nickname=None,
        gender=None,
        is_shiny=False,
        happiness=70,
        nature="hardy",
        level=5,
        experience=0,
        held_item_id=None,
        ability_id=None,
        iv_hp=0,
        iv_attack=0,
        iv_defense=0,
        iv_special_attack=0,
        iv_special_defense=0,
        iv_speed=0,
        ev_hp=0,
        ev_attack=0,
        ev_defense=0,
        ev_special_attack=0,
        ev_special_defense=0,
        ev_speed=0,
        current_hp=20,
        max_hp=20,
        attack=10,
        defense=10,
        special_attack=10,
        special_defense=10,
        speed=10,
        created_at=now,
        updated_at=now,
    )


def _make_party_slot_mock() -> MagicMock:
    return MagicMock(
        id=uuid.uuid4(),
        character_id=uuid.uuid4(),
        creature_id=uuid.uuid4(),
        slot=0,
    )


def _make_creature_move_mock() -> MagicMock:
    return MagicMock(
        id=uuid.uuid4(),
        creature_id=uuid.uuid4(),
        move_id=uuid.uuid4(),
        slot=0,
        current_pp=10,
        max_pp=10,
    )


def _make_unlocked_move_mock() -> MagicMock:
    return MagicMock(
        id=uuid.uuid4(),
        creature_id=uuid.uuid4(),
        move_id=uuid.uuid4(),
        status="unlocked",
        unlocked_at_level=5,
        created_at=datetime.now(UTC),
    )


# ---------------------------------------------------------------------------
# PlayerCreatureRepository
# ---------------------------------------------------------------------------


class TestPlayerCreatureRepository:
    async def test_get_by_owner(self, mock_session: AsyncMock) -> None:
        creature = _make_player_creature_mock()
        mock_session.execute.side_effect = [
            make_count_result(1),
            make_scalars_result([creature]),
        ]

        repo = PlayerCreatureRepository(mock_session)
        result = await repo.get_by_owner(uuid.uuid4())

        assert result.total == 1
        assert len(result.items) == 1
        assert mock_session.execute.await_count == 2

    async def test_get_by_owner_empty(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_count_result(0),
            make_scalars_result([]),
        ]

        repo = PlayerCreatureRepository(mock_session)
        result = await repo.get_by_owner(uuid.uuid4())

        assert result.total == 0
        assert result.items == []

    async def test_get_by_id_and_owner(self, mock_session: AsyncMock) -> None:
        creature = MagicMock(id=uuid.uuid4())
        mock_session.execute.return_value = make_scalar_result(creature)

        repo = PlayerCreatureRepository(mock_session)
        result = await repo.get_by_id_and_owner(creature.id, uuid.uuid4())

        assert result is creature
        mock_session.execute.assert_awaited_once()

    async def test_get_by_id_and_owner_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = PlayerCreatureRepository(mock_session)
        result = await repo.get_by_id_and_owner(uuid.uuid4(), uuid.uuid4())

        assert result is None


# ---------------------------------------------------------------------------
# PartySlotRepository
# ---------------------------------------------------------------------------


class TestPartySlotRepository:
    async def test_get_party(self, mock_session: AsyncMock) -> None:
        slot = _make_party_slot_mock()
        mock_session.execute.return_value = make_scalars_result([slot])

        repo = PartySlotRepository(mock_session)
        result = await repo.get_party(uuid.uuid4())

        assert len(result) == 1
        mock_session.execute.assert_awaited_once()

    async def test_get_by_slot(self, mock_session: AsyncMock) -> None:
        slot = MagicMock()
        mock_session.execute.return_value = make_scalar_result(slot)

        repo = PartySlotRepository(mock_session)
        result = await repo.get_by_slot(uuid.uuid4(), 0)

        assert result is slot
        mock_session.execute.assert_awaited_once()

    async def test_get_by_slot_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = PartySlotRepository(mock_session)
        result = await repo.get_by_slot(uuid.uuid4(), 5)

        assert result is None

    async def test_get_by_creature(self, mock_session: AsyncMock) -> None:
        slot = MagicMock()
        mock_session.execute.return_value = make_scalar_result(slot)

        repo = PartySlotRepository(mock_session)
        result = await repo.get_by_creature(uuid.uuid4(), uuid.uuid4())

        assert result is slot
        mock_session.execute.assert_awaited_once()

    async def test_get_by_creature_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = PartySlotRepository(mock_session)
        result = await repo.get_by_creature(uuid.uuid4(), uuid.uuid4())

        assert result is None

    async def test_count_party(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_count_result(3)

        repo = PartySlotRepository(mock_session)
        result = await repo.count_party(uuid.uuid4())

        assert result == 3
        mock_session.execute.assert_awaited_once()

    async def test_delete_all_for_character(self, mock_session: AsyncMock) -> None:
        repo = PartySlotRepository(mock_session)
        await repo.delete_all_for_character(uuid.uuid4())

        mock_session.execute.assert_awaited_once()
        mock_session.flush.assert_awaited_once()


# ---------------------------------------------------------------------------
# CreatureMoveRepository
# ---------------------------------------------------------------------------


class TestCreatureMoveRepository:
    async def test_get_by_creature(self, mock_session: AsyncMock) -> None:
        move = _make_creature_move_mock()
        mock_session.execute.return_value = make_scalars_result([move])

        repo = CreatureMoveRepository(mock_session)
        result = await repo.get_by_creature(uuid.uuid4())

        assert len(result) == 1
        mock_session.execute.assert_awaited_once()

    async def test_get_by_creature_and_slot(self, mock_session: AsyncMock) -> None:
        move = MagicMock()
        mock_session.execute.return_value = make_scalar_result(move)

        repo = CreatureMoveRepository(mock_session)
        result = await repo.get_by_creature_and_slot(uuid.uuid4(), 1)

        assert result is move
        mock_session.execute.assert_awaited_once()

    async def test_get_by_creature_and_slot_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = CreatureMoveRepository(mock_session)
        result = await repo.get_by_creature_and_slot(uuid.uuid4(), 3)

        assert result is None

    async def test_get_by_creature_and_move(self, mock_session: AsyncMock) -> None:
        move = MagicMock()
        mock_session.execute.return_value = make_scalar_result(move)

        repo = CreatureMoveRepository(mock_session)
        result = await repo.get_by_creature_and_move(uuid.uuid4(), uuid.uuid4())

        assert result is move
        mock_session.execute.assert_awaited_once()

    async def test_get_by_creature_and_move_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = CreatureMoveRepository(mock_session)
        result = await repo.get_by_creature_and_move(uuid.uuid4(), uuid.uuid4())

        assert result is None

    async def test_count_by_creature(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_count_result(4)

        repo = CreatureMoveRepository(mock_session)
        result = await repo.count_by_creature(uuid.uuid4())

        assert result == 4
        mock_session.execute.assert_awaited_once()

    async def test_save(self, mock_session: AsyncMock) -> None:
        move = _make_creature_move_mock()
        mock_session.refresh = AsyncMock()

        repo = CreatureMoveRepository(mock_session)
        result = await repo.save(move)

        mock_session.add.assert_called_once_with(move)
        mock_session.flush.assert_awaited_once()
        mock_session.refresh.assert_awaited_once_with(move)
        assert result is not None

    async def test_delete(self, mock_session: AsyncMock) -> None:
        move = MagicMock()

        repo = CreatureMoveRepository(mock_session)
        await repo.delete(move)

        mock_session.delete.assert_awaited_once_with(move)
        mock_session.flush.assert_awaited_once()

    async def test_restore_all_pp(self, mock_session: AsyncMock) -> None:
        repo = CreatureMoveRepository(mock_session)
        await repo.restore_all_pp(uuid.uuid4())

        mock_session.execute.assert_awaited_once()
        mock_session.flush.assert_awaited_once()


# ---------------------------------------------------------------------------
# CreatureUnlockedMoveRepository
# ---------------------------------------------------------------------------


class TestCreatureUnlockedMoveRepository:
    async def test_get_available(self, mock_session: AsyncMock) -> None:
        unlocked = _make_unlocked_move_mock()
        mock_session.execute.return_value = make_scalars_result([unlocked])

        repo = CreatureUnlockedMoveRepository(mock_session)
        result = await repo.get_available(uuid.uuid4())

        assert len(result) == 1
        mock_session.execute.assert_awaited_once()

    async def test_get_unlocked_by_move(self, mock_session: AsyncMock) -> None:
        unlocked = MagicMock()
        mock_session.execute.return_value = make_scalar_result(unlocked)

        repo = CreatureUnlockedMoveRepository(mock_session)
        result = await repo.get_unlocked_by_move(uuid.uuid4(), uuid.uuid4())

        assert result is unlocked
        mock_session.execute.assert_awaited_once()

    async def test_get_unlocked_by_move_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = CreatureUnlockedMoveRepository(mock_session)
        result = await repo.get_unlocked_by_move(uuid.uuid4(), uuid.uuid4())

        assert result is None

    async def test_get_unlocked_move_ids(self, mock_session: AsyncMock) -> None:
        move_id_1 = uuid.uuid4()
        move_id_2 = uuid.uuid4()
        mock_session.execute.return_value = make_scalars_result([move_id_1, move_id_2])

        repo = CreatureUnlockedMoveRepository(mock_session)
        result = await repo.get_unlocked_move_ids(uuid.uuid4())

        assert result == [move_id_1, move_id_2]
        mock_session.execute.assert_awaited_once()

    async def test_save(self, mock_session: AsyncMock) -> None:
        record = _make_unlocked_move_mock()
        mock_session.refresh = AsyncMock()

        repo = CreatureUnlockedMoveRepository(mock_session)
        result = await repo.save(record)

        mock_session.add.assert_called_once_with(record)
        mock_session.flush.assert_awaited_once()
        mock_session.refresh.assert_awaited_once_with(record)
        assert result is not None

    async def test_bulk_save(self, mock_session: AsyncMock) -> None:
        records = [MagicMock(), MagicMock()]

        repo = CreatureUnlockedMoveRepository(mock_session)
        await repo.bulk_save(records)  # type: ignore[arg-type]

        mock_session.add_all.assert_called_once_with(records)
        mock_session.flush.assert_awaited_once()
