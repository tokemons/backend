import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError
from src.core.exceptions import ValidationError as AppValidationError
from src.modules.creature_species.dto import SpeciesLearnsetReadDTO
from src.modules.player_creatures import services
from src.modules.player_creatures.dto import CreatureMoveReadDTO, CreatureUnlockedMoveReadDTO, LearnMoveDTO
from src.modules.player_creatures.models import CreatureMove, CreatureUnlockedMove

_PATCH_CREATURE = "src.modules.player_creatures.services.PlayerCreatureRepository"
_PATCH_CMOVE = "src.modules.player_creatures.services.CreatureMoveRepository"
_PATCH_CUNLOCK = "src.modules.player_creatures.services.CreatureUnlockedMoveRepository"
_PATCH_MOVE = "src.modules.player_creatures.services.MoveRepository"


class TestCreatureMoveServices:
    def setup_method(self) -> None:
        self.session = AsyncMock()
        self.creature_repo = AsyncMock()
        self.cmove_repo = AsyncMock()
        self.cunlock_repo = AsyncMock()
        self.move_repo = AsyncMock()

    @contextmanager
    def _patch_ownership(self) -> Iterator[None]:
        """Creature repo returns a creature (ownership valid)."""
        self.creature_repo.get_by_id_and_owner.return_value = AsyncMock()
        with patch(_PATCH_CREATURE, return_value=self.creature_repo):
            yield

    # ── learn_move ──────────────────────────────────────

    async def test_learn_move_from_unlocked(self) -> None:
        """BR-ABL-016: learn move from unlocked record, sets status→learned."""
        creature_id = uuid.uuid4()
        character_id = uuid.uuid4()
        move_id = uuid.uuid4()

        unlock_record = CreatureUnlockedMove(
            creature_id=creature_id,
            move_id=move_id,
            unlocked_at_level=5,
            status="unlocked",
        )
        self.cunlock_repo.get_unlocked_by_move.return_value = unlock_record
        self.cmove_repo.get_by_creature_and_move.return_value = None
        self.cmove_repo.get_by_creature_and_slot.return_value = None

        fake_move = AsyncMock()
        fake_move.pp = 15
        self.move_repo.get_by_id_or_raise.return_value = fake_move

        expected = CreatureMoveReadDTO(
            id=uuid.uuid4(),
            creature_id=creature_id,
            move_id=move_id,
            slot=0,
            current_pp=15,
            max_pp=15,
        )
        self.cmove_repo.save.return_value = expected

        data = LearnMoveDTO(move_id=move_id, slot=0)

        with (
            self._patch_ownership(),
            patch(_PATCH_CMOVE, return_value=self.cmove_repo),
            patch(_PATCH_CUNLOCK, return_value=self.cunlock_repo),
            patch(_PATCH_MOVE, return_value=self.move_repo),
        ):
            result = await services.learn_move(self.session, creature_id, character_id, data)

        assert result.move_id == move_id
        assert result.current_pp == 15
        assert unlock_record.status == "learned"

    async def test_learn_move_no_unlock_raises(self) -> None:
        """BR-ABL-014: move not unlocked → ValidationError."""
        creature_id = uuid.uuid4()
        character_id = uuid.uuid4()
        move_id = uuid.uuid4()

        self.cunlock_repo.get_unlocked_by_move.return_value = None

        data = LearnMoveDTO(move_id=move_id, slot=0)

        with (
            self._patch_ownership(),
            patch(_PATCH_CMOVE, return_value=self.cmove_repo),
            patch(_PATCH_CUNLOCK, return_value=self.cunlock_repo),
            pytest.raises(AppValidationError, match="not unlocked"),
        ):
            await services.learn_move(self.session, creature_id, character_id, data)

    async def test_learn_move_duplicate_raises(self) -> None:
        """BR-ABL-015: move already equipped → ConflictError."""
        creature_id = uuid.uuid4()
        character_id = uuid.uuid4()
        move_id = uuid.uuid4()

        unlock_record = CreatureUnlockedMove(
            creature_id=creature_id,
            move_id=move_id,
            unlocked_at_level=5,
            status="unlocked",
        )
        self.cunlock_repo.get_unlocked_by_move.return_value = unlock_record
        self.cmove_repo.get_by_creature_and_move.return_value = CreatureMove(
            creature_id=creature_id,
            move_id=move_id,
            slot=0,
            current_pp=15,
            max_pp=15,
        )

        data = LearnMoveDTO(move_id=move_id, slot=1)

        with (
            self._patch_ownership(),
            patch(_PATCH_CMOVE, return_value=self.cmove_repo),
            patch(_PATCH_CUNLOCK, return_value=self.cunlock_repo),
            pytest.raises(ConflictError, match="already equipped"),
        ):
            await services.learn_move(self.session, creature_id, character_id, data)

    async def test_learn_move_replaces_slot(self) -> None:
        """BR-ABL-013: occupied slot by different move → replace."""
        creature_id = uuid.uuid4()
        character_id = uuid.uuid4()
        move_id = uuid.uuid4()
        old_move_id = uuid.uuid4()

        unlock_record = CreatureUnlockedMove(
            creature_id=creature_id,
            move_id=move_id,
            unlocked_at_level=5,
            status="unlocked",
        )
        self.cunlock_repo.get_unlocked_by_move.return_value = unlock_record
        self.cmove_repo.get_by_creature_and_move.return_value = None

        # Slot occupied by different move
        old_creature_move = CreatureMove(
            creature_id=creature_id,
            move_id=old_move_id,
            slot=0,
            current_pp=10,
            max_pp=10,
        )
        self.cmove_repo.get_by_creature_and_slot.return_value = old_creature_move

        fake_move = AsyncMock()
        fake_move.pp = 15
        self.move_repo.get_by_id_or_raise.return_value = fake_move

        expected = CreatureMoveReadDTO(
            id=uuid.uuid4(),
            creature_id=creature_id,
            move_id=move_id,
            slot=0,
            current_pp=15,
            max_pp=15,
        )
        self.cmove_repo.save.return_value = expected

        data = LearnMoveDTO(move_id=move_id, slot=0)

        with (
            self._patch_ownership(),
            patch(_PATCH_CMOVE, return_value=self.cmove_repo),
            patch(_PATCH_CUNLOCK, return_value=self.cunlock_repo),
            patch(_PATCH_MOVE, return_value=self.move_repo),
        ):
            result = await services.learn_move(self.session, creature_id, character_id, data)

        # Old move was deleted
        self.cmove_repo.delete.assert_awaited_once_with(old_creature_move)
        assert result.move_id == move_id

    # ── forget_move ─────────────────────────────────────

    async def test_forget_move_no_restore(self) -> None:
        """BR-ABL-017: forget removes move, no unlock restore."""
        creature_id = uuid.uuid4()
        character_id = uuid.uuid4()

        existing = CreatureMove(
            creature_id=creature_id,
            move_id=uuid.uuid4(),
            slot=0,
            current_pp=15,
            max_pp=15,
        )
        self.cmove_repo.get_by_creature_and_slot.return_value = existing

        with (
            self._patch_ownership(),
            patch(_PATCH_CMOVE, return_value=self.cmove_repo),
        ):
            await services.forget_move(self.session, creature_id, character_id, 0)

        self.cmove_repo.delete.assert_awaited_once_with(existing)

    async def test_forget_move_not_found(self) -> None:
        creature_id = uuid.uuid4()
        character_id = uuid.uuid4()
        self.cmove_repo.get_by_creature_and_slot.return_value = None

        with (
            self._patch_ownership(),
            patch(_PATCH_CMOVE, return_value=self.cmove_repo),
            pytest.raises(NotFoundError, match="No move in this slot"),
        ):
            await services.forget_move(self.session, creature_id, character_id, 0)

    # ── restore_pp ──────────────────────────────────────

    async def test_restore_pp(self) -> None:
        """BR-ABL-018: restores all pp."""
        creature_id = uuid.uuid4()
        character_id = uuid.uuid4()

        moves = [
            CreatureMoveReadDTO(
                id=uuid.uuid4(),
                creature_id=creature_id,
                move_id=uuid.uuid4(),
                slot=0,
                current_pp=15,
                max_pp=15,
            ),
        ]
        self.cmove_repo.restore_all_pp.return_value = None
        self.cmove_repo.get_by_creature.return_value = moves

        with (
            self._patch_ownership(),
            patch(_PATCH_CMOVE, return_value=self.cmove_repo),
        ):
            result = await services.restore_pp(self.session, creature_id, character_id)

        self.cmove_repo.restore_all_pp.assert_awaited_once_with(creature_id)
        assert len(result) == 1

    # ── get_available_moves ─────────────────────────────

    async def test_get_available_moves(self) -> None:
        """BR-ABL-029: returns unlocked moves."""
        creature_id = uuid.uuid4()
        character_id = uuid.uuid4()

        available = [
            CreatureUnlockedMoveReadDTO(
                id=uuid.uuid4(),
                creature_id=creature_id,
                move_id=uuid.uuid4(),
                status="unlocked",
                unlocked_at_level=5,
                created_at=AsyncMock(),
            ),
        ]
        self.cunlock_repo.get_available.return_value = available

        with (
            self._patch_ownership(),
            patch(_PATCH_CUNLOCK, return_value=self.cunlock_repo),
        ):
            result = await services.get_available_moves(self.session, creature_id, character_id)

        assert len(result) == 1
        assert result[0].status == "unlocked"

    # ── unlock_moves_for_level ──────────────────────────

    async def test_unlock_moves_for_level(self) -> None:
        """BR-ABL-021: unlocks level-up moves."""
        creature_id = uuid.uuid4()
        species_id = uuid.uuid4()
        move_id = uuid.uuid4()

        learnset_repo = AsyncMock()

        learnset_repo.get_by_species_for_level.return_value = [
            SpeciesLearnsetReadDTO(
                id=uuid.uuid4(),
                species_id=species_id,
                move_id=move_id,
                learn_method="level_up",
                level_required=5,
            ),
        ]
        self.cunlock_repo.get_unlocked_move_ids.return_value = []  # none unlocked yet
        self.cunlock_repo.bulk_save.return_value = None

        with (
            patch(
                "src.modules.player_creatures.services.SpeciesLearnsetRepository",
                return_value=learnset_repo,
            ),
            patch(_PATCH_CUNLOCK, return_value=self.cunlock_repo),
        ):
            await services.unlock_moves_for_level(self.session, creature_id, species_id, 5)

        self.cunlock_repo.bulk_save.assert_awaited_once()
        saved_records = self.cunlock_repo.bulk_save.call_args[0][0]
        assert len(saved_records) == 1
        assert saved_records[0].move_id == move_id

    async def test_unlock_moves_skips_already_unlocked(self) -> None:
        """BR-ABL-021: doesn't re-unlock moves."""
        creature_id = uuid.uuid4()
        species_id = uuid.uuid4()
        move_id = uuid.uuid4()

        learnset_repo = AsyncMock()

        learnset_repo.get_by_species_for_level.return_value = [
            SpeciesLearnsetReadDTO(
                id=uuid.uuid4(),
                species_id=species_id,
                move_id=move_id,
                learn_method="level_up",
                level_required=5,
            ),
        ]
        self.cunlock_repo.get_unlocked_move_ids.return_value = [move_id]  # already unlocked

        with (
            patch(
                "src.modules.player_creatures.services.SpeciesLearnsetRepository",
                return_value=learnset_repo,
            ),
            patch(_PATCH_CUNLOCK, return_value=self.cunlock_repo),
        ):
            await services.unlock_moves_for_level(self.session, creature_id, species_id, 5)

        # Should not call bulk_save since move already unlocked
        self.cunlock_repo.bulk_save.assert_not_awaited()

    # ── _init_starter_moves ──────────────────────────────

    async def test_init_starter_moves_equips_unlocked(self) -> None:
        """Starter gets unlocked moves auto-equipped into slots."""
        creature_id = uuid.uuid4()
        species_id = uuid.uuid4()
        move_id_1 = uuid.uuid4()
        move_id_2 = uuid.uuid4()

        unlocked = [
            CreatureUnlockedMoveReadDTO(
                id=uuid.uuid4(),
                creature_id=creature_id,
                move_id=move_id_1,
                status="unlocked",
                unlocked_at_level=1,
                created_at=AsyncMock(),
            ),
            CreatureUnlockedMoveReadDTO(
                id=uuid.uuid4(),
                creature_id=creature_id,
                move_id=move_id_2,
                status="unlocked",
                unlocked_at_level=4,
                created_at=AsyncMock(),
            ),
        ]
        self.cunlock_repo.get_available.return_value = unlocked

        unlock_record_1 = CreatureUnlockedMove(
            creature_id=creature_id,
            move_id=move_id_1,
            unlocked_at_level=1,
            status="unlocked",
        )
        unlock_record_2 = CreatureUnlockedMove(
            creature_id=creature_id,
            move_id=move_id_2,
            unlocked_at_level=4,
            status="unlocked",
        )
        self.cunlock_repo.get_unlocked_by_move.side_effect = [unlock_record_1, unlock_record_2]

        fake_move = AsyncMock()
        fake_move.pp = 35
        self.move_repo.get_by_id.return_value = fake_move

        self.cmove_repo.save.return_value = CreatureMoveReadDTO(
            id=uuid.uuid4(),
            creature_id=creature_id,
            move_id=move_id_1,
            slot=0,
            current_pp=35,
            max_pp=35,
        )

        with (
            patch(
                "src.modules.player_creatures.services.unlock_moves_for_level",
                new_callable=AsyncMock,
            ) as mock_unlock,
            patch(_PATCH_CUNLOCK, return_value=self.cunlock_repo),
            patch(_PATCH_CMOVE, return_value=self.cmove_repo),
            patch(_PATCH_MOVE, return_value=self.move_repo),
        ):
            await services._init_starter_moves(self.session, creature_id, species_id, 5)

        mock_unlock.assert_awaited_once_with(self.session, creature_id, species_id, 5)
        assert self.cmove_repo.save.await_count == 2
        assert unlock_record_1.status == "learned"
        assert unlock_record_2.status == "learned"

    async def test_init_starter_moves_no_learnset(self) -> None:
        """No moves available — nothing equipped."""
        creature_id = uuid.uuid4()
        species_id = uuid.uuid4()

        self.cunlock_repo.get_available.return_value = []

        with (
            patch(
                "src.modules.player_creatures.services.unlock_moves_for_level",
                new_callable=AsyncMock,
            ),
            patch(_PATCH_CUNLOCK, return_value=self.cunlock_repo),
        ):
            await services._init_starter_moves(self.session, creature_id, species_id, 5)

        self.cmove_repo.save.assert_not_awaited()
