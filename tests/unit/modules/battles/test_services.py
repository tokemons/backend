from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.core.types.repositories import PaginatedResult
from src.modules.battles.constants import BattleAction, BattleStatus, BattleType
from src.modules.battles.dto import BattleReadDTO, SubmitActionDTO
from src.modules.battles.engine.state import TurnResult
from src.modules.battles.services import battle_service
from src.modules.battles.services.session_manager import BattleSessionManager
from tests.factories.battles import build_battle_session, build_creature_battle_state, build_turn_action

_PATCH_BATTLE_REPO = "src.modules.battles.services.battle_service.BattleRepository"
_PATCH_TURN_REPO = "src.modules.battles.services.battle_service.BattleTurnRepository"
_PATCH_LOAD_PLAYER = "src.modules.battles.services.battle_service.load_player_creature_state"
_PATCH_LOAD_WILD = "src.modules.battles.services.battle_service.load_wild_creature_state"
_PATCH_RESOLVE_TURN = "src.modules.battles.services.battle_service.resolve_turn"
_PATCH_APPLY_ENTRY = "src.modules.battles.services.battle_service.apply_on_entry_ability"
_PATCH_END_BATTLE = "src.modules.battles.services.battle_service._end_battle"
_PATCH_GET_DETAILS = "src.modules.battles.services.battle_service.get_battle_details"
_PATCH_RESOLVE_MOVE = "src.modules.battles.services.battle_service._resolve_move_action"


def _make_battle_read_dto(**kwargs: Any) -> BattleReadDTO:
    now = datetime.now(tz=UTC)
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        "initiator_character_id": uuid.uuid4(),
        "opponent_character_id": None,
        "initiator_creature_id": uuid.uuid4(),
        "opponent_creature_id": uuid.uuid4(),
        "map_id": None,
        "status": BattleStatus.ACTIVE,
        "winner_character_id": None,
        "battle_type": BattleType.WILD,
        "total_turns": 0,
        "started_at": now,
        "ended_at": None,
        "created_at": now,
        "updated_at": now,
    }
    defaults.update(kwargs)
    return BattleReadDTO(**defaults)


def _make_battle_model(**kwargs: Any) -> MagicMock:
    now = datetime.now(tz=UTC)
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        "status": BattleStatus.ACTIVE,
        "total_turns": 0,
        "started_at": now,
        "ended_at": None,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


# ── Start Battle ──


class TestStartBattle:
    async def test_happy_path_wild(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        init_state = build_creature_battle_state(owner_character_id=initiator_id, current_hp=100)
        opp_state = build_creature_battle_state(current_hp=100)

        expected = _make_battle_read_dto(initiator_character_id=initiator_id, battle_type=BattleType.WILD)
        battle_repo = AsyncMock()
        battle_repo.save.return_value = expected

        with (
            patch(_PATCH_BATTLE_REPO, return_value=battle_repo),
            patch(_PATCH_LOAD_PLAYER, return_value=init_state),
            patch(_PATCH_LOAD_WILD, return_value=opp_state),
            patch(_PATCH_APPLY_ENTRY, return_value=[]),
        ):
            result = await battle_service.start_battle(
                session,
                manager,
                initiator_character_id=initiator_id,
                initiator_creature_id=uuid.uuid4(),
                opponent_creature_id=uuid.uuid4(),
                battle_type=BattleType.WILD,
            )

        assert result.battle == expected
        assert result.entry_events == []
        assert manager.is_in_battle(initiator_id)

    async def test_happy_path_pvp(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        init_state = build_creature_battle_state(owner_character_id=initiator_id)
        opp_state = build_creature_battle_state(owner_character_id=opponent_id)

        expected = _make_battle_read_dto(battle_type=BattleType.PVP, opponent_character_id=opponent_id)
        battle_repo = AsyncMock()
        battle_repo.save.return_value = expected

        with (
            patch(_PATCH_BATTLE_REPO, return_value=battle_repo),
            patch(_PATCH_LOAD_PLAYER, side_effect=[init_state, opp_state]),
            patch(_PATCH_APPLY_ENTRY, return_value=[]),
        ):
            result = await battle_service.start_battle(
                session,
                manager,
                initiator_character_id=initiator_id,
                initiator_creature_id=uuid.uuid4(),
                opponent_creature_id=uuid.uuid4(),
                battle_type=BattleType.PVP,
                opponent_character_id=opponent_id,
            )

        assert result.battle == expected
        assert result.entry_events == []
        assert manager.is_in_battle(initiator_id)
        assert manager.is_in_battle(opponent_id)

    async def test_initiator_already_in_battle(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        bs = build_battle_session(initiator_id=initiator_id)
        manager.create_session(bs)

        with pytest.raises(ConflictError, match="already in a battle"):
            await battle_service.start_battle(
                session,
                manager,
                initiator_character_id=initiator_id,
                initiator_creature_id=uuid.uuid4(),
                opponent_creature_id=uuid.uuid4(),
                battle_type=BattleType.WILD,
            )

    async def test_opponent_already_in_battle(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        opponent_id = uuid.uuid4()
        bs = build_battle_session(opponent_id=opponent_id)
        manager.create_session(bs)

        with pytest.raises(ConflictError, match="Opponent is already in a battle"):
            await battle_service.start_battle(
                session,
                manager,
                initiator_character_id=uuid.uuid4(),
                initiator_creature_id=uuid.uuid4(),
                opponent_creature_id=uuid.uuid4(),
                battle_type=BattleType.PVP,
                opponent_character_id=opponent_id,
            )

    async def test_initiator_creature_no_hp(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        init_state = build_creature_battle_state(current_hp=0)

        with (
            patch(_PATCH_LOAD_PLAYER, return_value=init_state),
            pytest.raises(ValidationError, match="Initiator creature has no HP"),
        ):
            await battle_service.start_battle(
                session,
                manager,
                initiator_character_id=uuid.uuid4(),
                initiator_creature_id=uuid.uuid4(),
                opponent_creature_id=uuid.uuid4(),
                battle_type=BattleType.WILD,
            )

    async def test_opponent_creature_no_hp(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        init_state = build_creature_battle_state(current_hp=100)
        opp_state = build_creature_battle_state(current_hp=0)

        with (
            patch(_PATCH_LOAD_PLAYER, return_value=init_state),
            patch(_PATCH_LOAD_WILD, return_value=opp_state),
            pytest.raises(ValidationError, match="Opponent creature has no HP"),
        ):
            await battle_service.start_battle(
                session,
                manager,
                initiator_character_id=uuid.uuid4(),
                initiator_creature_id=uuid.uuid4(),
                opponent_creature_id=uuid.uuid4(),
                battle_type=BattleType.WILD,
            )


# ── Submit Action ──


class TestSubmitAction:
    async def test_no_active_battle(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        dto = SubmitActionDTO(action="attack", move_id=uuid.uuid4())

        with pytest.raises(NotFoundError, match="No active battle found"):
            await battle_service.submit_action(session, manager, uuid.uuid4(), dto)

    async def test_pvp_stores_initiator_action_waits_for_opponent(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        bs = build_battle_session(
            initiator_id=initiator_id,
            opponent_id=opponent_id,
            battle_type=BattleType.PVP,
        )
        manager.create_session(bs)

        dto = SubmitActionDTO(action="attack", move_id=uuid.uuid4())
        resolved_action = build_turn_action()

        with patch(_PATCH_RESOLVE_MOVE, return_value=resolved_action):
            result = await battle_service.submit_action(session, manager, initiator_id, dto)

        assert result is None
        assert bs.initiator_action is not None
        assert bs.initiator_action.action == BattleAction.ATTACK

    async def test_pvp_stores_opponent_action(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        bs = build_battle_session(
            initiator_id=initiator_id,
            opponent_id=opponent_id,
            battle_type=BattleType.PVP,
        )
        manager.create_session(bs)

        dto = SubmitActionDTO(action="attack", move_id=uuid.uuid4())
        resolved_action = build_turn_action()

        with patch(_PATCH_RESOLVE_MOVE, return_value=resolved_action):
            result = await battle_service.submit_action(session, manager, opponent_id, dto)

        assert result is None
        assert bs.opponent_action is not None
        assert bs.opponent_action.action == BattleAction.ATTACK

    async def test_wild_auto_generates_opponent_and_resolves(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        battle_id = uuid.uuid4()
        bs = build_battle_session(
            battle_id=battle_id,
            initiator_id=initiator_id,
            battle_type=BattleType.WILD,
        )
        manager.create_session(bs)

        dto = SubmitActionDTO(action="attack", move_id=uuid.uuid4())
        turn_result = TurnResult(events=[], battle_ended=False)
        resolved_action = build_turn_action()

        battle_repo = AsyncMock()
        battle_repo.get_by_id.return_value = _make_battle_model(id=battle_id)
        turn_repo = AsyncMock()

        with (
            patch(_PATCH_RESOLVE_MOVE, return_value=resolved_action),
            patch(_PATCH_BATTLE_REPO, return_value=battle_repo),
            patch(_PATCH_TURN_REPO, return_value=turn_repo),
            patch(_PATCH_RESOLVE_TURN, return_value=turn_result),
        ):
            result = await battle_service.submit_action(session, manager, initiator_id, dto)

        assert result is not None
        assert result.battle_ended is False
        turn_repo.save.assert_awaited_once()

    async def test_both_actions_resolve_turn_pvp(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        battle_id = uuid.uuid4()
        bs = build_battle_session(
            battle_id=battle_id,
            initiator_id=initiator_id,
            opponent_id=opponent_id,
            battle_type=BattleType.PVP,
        )
        bs.opponent_action = build_turn_action()
        manager.create_session(bs)

        dto = SubmitActionDTO(action="attack", move_id=uuid.uuid4())
        turn_result = TurnResult(events=[], battle_ended=False)
        resolved_action = build_turn_action()

        battle_repo = AsyncMock()
        battle_repo.get_by_id.return_value = _make_battle_model(id=battle_id)
        turn_repo = AsyncMock()

        with (
            patch(_PATCH_RESOLVE_MOVE, return_value=resolved_action),
            patch(_PATCH_BATTLE_REPO, return_value=battle_repo),
            patch(_PATCH_TURN_REPO, return_value=turn_repo),
            patch(_PATCH_RESOLVE_TURN, return_value=turn_result),
        ):
            result = await battle_service.submit_action(session, manager, initiator_id, dto)

        assert result is not None
        turn_repo.save.assert_awaited_once()

    async def test_battle_end_calls_end_battle(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        battle_id = uuid.uuid4()
        bs = build_battle_session(
            battle_id=battle_id,
            initiator_id=initiator_id,
            battle_type=BattleType.WILD,
        )
        manager.create_session(bs)

        dto = SubmitActionDTO(action="attack", move_id=uuid.uuid4())
        turn_result = TurnResult(events=[], battle_ended=True, winner_character_id=initiator_id)
        resolved_action = build_turn_action()

        battle_repo = AsyncMock()
        battle_repo.get_by_id.return_value = _make_battle_model(id=battle_id)
        turn_repo = AsyncMock()

        with (
            patch(_PATCH_RESOLVE_MOVE, return_value=resolved_action),
            patch(_PATCH_BATTLE_REPO, return_value=battle_repo),
            patch(_PATCH_TURN_REPO, return_value=turn_repo),
            patch(_PATCH_RESOLVE_TURN, return_value=turn_result),
            patch(_PATCH_END_BATTLE) as mock_end,
        ):
            result = await battle_service.submit_action(session, manager, initiator_id, dto)

        assert result is not None
        assert result.battle_ended is True
        mock_end.assert_awaited_once()

    async def test_non_participant_raises(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        outsider_id = uuid.uuid4()
        bs = build_battle_session(
            initiator_id=initiator_id,
            opponent_id=opponent_id,
            battle_type=BattleType.PVP,
        )
        manager.create_session(bs)

        dto = SubmitActionDTO(action="attack", move_id=uuid.uuid4())

        with pytest.raises(NotFoundError, match="No active battle found"):
            await battle_service.submit_action(session, manager, outsider_id, dto)


class TestResolveMoveAction:
    async def test_attack_resolves_move_from_db(self) -> None:
        session = AsyncMock()
        creature_id = uuid.uuid4()
        move_id = uuid.uuid4()

        creature_move = MagicMock()
        creature_move.current_pp = 5

        move = MagicMock()
        move.id = move_id
        move.power = 90
        move.move_type.value = "fire"
        move.category.value = "physical"

        creature_move_repo = AsyncMock()
        creature_move_repo.get_by_creature_and_move.return_value = creature_move
        move_repo = AsyncMock()
        move_repo.get_by_id.return_value = move

        with (
            patch(
                "src.modules.battles.services.battle_service.CreatureMoveRepository", return_value=creature_move_repo
            ),
            patch("src.modules.battles.services.battle_service.MoveRepository", return_value=move_repo),
        ):
            dto = SubmitActionDTO(action="attack", move_id=move_id)
            result = await battle_service._resolve_move_action(session, creature_id, dto)

        assert result.action == BattleAction.ATTACK
        assert result.move_id == move_id
        assert result.move_power == 90
        assert result.move_type == "fire"
        assert result.move_category == "physical"
        assert creature_move.current_pp == 4
        session.flush.assert_awaited_once()

    async def test_attack_creature_doesnt_know_move(self) -> None:
        session = AsyncMock()
        creature_id = uuid.uuid4()
        move_id = uuid.uuid4()
        dto = SubmitActionDTO(action="attack", move_id=move_id)

        creature_move_repo = AsyncMock()
        creature_move_repo.get_by_creature_and_move.return_value = None

        with (
            patch(
                "src.modules.battles.services.battle_service.CreatureMoveRepository", return_value=creature_move_repo
            ),
            pytest.raises(ValidationError, match="Creature does not know this move"),
        ):
            await battle_service._resolve_move_action(session, creature_id, dto)

    async def test_attack_move_no_pp(self) -> None:
        session = AsyncMock()
        creature_id = uuid.uuid4()
        move_id = uuid.uuid4()
        dto = SubmitActionDTO(action="attack", move_id=move_id)

        creature_move = MagicMock()
        creature_move.current_pp = 0

        creature_move_repo = AsyncMock()
        creature_move_repo.get_by_creature_and_move.return_value = creature_move

        with (
            patch(
                "src.modules.battles.services.battle_service.CreatureMoveRepository", return_value=creature_move_repo
            ),
            pytest.raises(ValidationError, match="Move has no PP remaining"),
        ):
            await battle_service._resolve_move_action(session, creature_id, dto)

    async def test_attack_move_not_found(self) -> None:
        session = AsyncMock()
        creature_id = uuid.uuid4()
        move_id = uuid.uuid4()
        dto = SubmitActionDTO(action="attack", move_id=move_id)

        creature_move = MagicMock()
        creature_move.current_pp = 5

        creature_move_repo = AsyncMock()
        creature_move_repo.get_by_creature_and_move.return_value = creature_move
        move_repo = AsyncMock()
        move_repo.get_by_id.return_value = None

        with (
            patch(
                "src.modules.battles.services.battle_service.CreatureMoveRepository", return_value=creature_move_repo
            ),
            patch("src.modules.battles.services.battle_service.MoveRepository", return_value=move_repo),
            pytest.raises(ValidationError, match="Move not found"),
        ):
            await battle_service._resolve_move_action(session, creature_id, dto)

    async def test_non_attack_action_skips_move_resolution(self) -> None:
        session = AsyncMock()
        creature_id = uuid.uuid4()

        dto = SubmitActionDTO(action="run")
        result = await battle_service._resolve_move_action(session, creature_id, dto)

        assert result.action == BattleAction.RUN
        assert result.move_id is None
        assert result.move_power is None


# ── Forfeit Battle ──


class TestForfeitBattle:
    async def test_no_active_battle(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()
        event_bus = AsyncMock()

        with pytest.raises(NotFoundError, match="No active battle found"):
            await battle_service.forfeit_battle(session, manager, event_bus, uuid.uuid4())

    async def test_initiator_forfeits_opponent_wins(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()
        event_bus = AsyncMock()

        initiator_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        battle_id = uuid.uuid4()

        bs = build_battle_session(
            battle_id=battle_id,
            initiator_id=initiator_id,
            opponent_id=opponent_id,
            battle_type=BattleType.PVP,
        )
        manager.create_session(bs)

        expected = _make_battle_read_dto(id=battle_id, status=BattleStatus.FORFEIT, winner_character_id=opponent_id)

        with (
            patch(_PATCH_END_BATTLE) as mock_end,
            patch(_PATCH_GET_DETAILS, return_value=expected),
        ):
            result = await battle_service.forfeit_battle(session, manager, event_bus, initiator_id)

        mock_end.assert_awaited_once_with(session, manager, bs, opponent_id, BattleStatus.FORFEIT)
        event_bus.emit.assert_awaited_once()
        assert result == expected

    async def test_wild_forfeit_no_event_emitted(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()
        event_bus = AsyncMock()

        initiator_id = uuid.uuid4()
        battle_id = uuid.uuid4()

        bs = build_battle_session(
            battle_id=battle_id,
            initiator_id=initiator_id,
            opponent_id=None,
            battle_type=BattleType.WILD,
        )
        manager.create_session(bs)

        expected = _make_battle_read_dto(id=battle_id, status=BattleStatus.FORFEIT)

        with (
            patch(_PATCH_END_BATTLE),
            patch(_PATCH_GET_DETAILS, return_value=expected),
        ):
            await battle_service.forfeit_battle(session, manager, event_bus, initiator_id)

        # Wild battle forfeit: winner_id is None (opponent_id is None), so no event
        event_bus.emit.assert_not_awaited()


# ── Get Battle Details ──


class TestGetBattleDetails:
    async def test_success(self) -> None:
        session = AsyncMock()
        battle_id = uuid.uuid4()
        character_id = uuid.uuid4()

        battle_model = _make_battle_model(id=battle_id)
        expected = _make_battle_read_dto(id=battle_id)

        battle_repo = AsyncMock()
        battle_repo.get_by_id_for_character.return_value = battle_model

        with (
            patch(_PATCH_BATTLE_REPO, return_value=battle_repo),
            patch.object(BattleReadDTO, "model_validate", return_value=expected),
        ):
            result = await battle_service.get_battle_details(session, battle_id, character_id)

        assert result == expected
        battle_repo.get_by_id_for_character.assert_awaited_once_with(battle_id, character_id)

    async def test_not_found(self) -> None:
        session = AsyncMock()
        battle_repo = AsyncMock()
        battle_repo.get_by_id_for_character.return_value = None

        with (
            patch(_PATCH_BATTLE_REPO, return_value=battle_repo),
            pytest.raises(NotFoundError, match="Battle not found"),
        ):
            await battle_service.get_battle_details(session, uuid.uuid4(), uuid.uuid4())


# ── Get Battle History ──


class TestGetBattleHistory:
    async def test_delegates_to_repo(self) -> None:
        session = AsyncMock()
        character_id = uuid.uuid4()

        battle_repo = AsyncMock()
        paginated: PaginatedResult[Any] = PaginatedResult(items=[], total=0)
        battle_repo.get_history_paginated.return_value = paginated

        with patch(_PATCH_BATTLE_REPO, return_value=battle_repo):
            result = await battle_service.get_battle_history(session, character_id, limit=10, offset=0)

        assert result.total == 0
        battle_repo.get_history_paginated.assert_awaited_once_with(character_id, limit=10, offset=0)


# ── Get Battle Turns ──


class TestGetBattleTurns:
    async def test_success(self) -> None:
        session = AsyncMock()
        battle_id = uuid.uuid4()
        character_id = uuid.uuid4()

        battle_model = _make_battle_model(id=battle_id)
        battle_repo = AsyncMock()
        battle_repo.get_by_id_for_character.return_value = battle_model

        turns: list[object] = [MagicMock(), MagicMock()]
        turn_repo = AsyncMock()
        turn_repo.get_turns_for_battle.return_value = turns

        with (
            patch(_PATCH_BATTLE_REPO, return_value=battle_repo),
            patch(_PATCH_TURN_REPO, return_value=turn_repo),
        ):
            result = await battle_service.get_battle_turns(session, battle_id, character_id)

        assert result == turns
        turn_repo.get_turns_for_battle.assert_awaited_once_with(battle_id)

    async def test_not_found(self) -> None:
        session = AsyncMock()
        battle_repo = AsyncMock()
        battle_repo.get_by_id_for_character.return_value = None

        with (
            patch(_PATCH_BATTLE_REPO, return_value=battle_repo),
            pytest.raises(NotFoundError, match="Battle not found"),
        ):
            await battle_service.get_battle_turns(session, uuid.uuid4(), uuid.uuid4())


# ── Attempt Run ──


_PATCH_CALC_ESCAPE = "src.modules.battles.services.battle_service.calculate_escape_chance"


class TestAttemptRun:
    async def test_no_active_battle(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        with pytest.raises(NotFoundError, match="No active battle found"):
            await battle_service.attempt_run(session, manager, uuid.uuid4())

    async def test_cannot_run_from_pvp(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        bs = build_battle_session(
            initiator_id=initiator_id,
            battle_type=BattleType.PVP,
        )
        manager.create_session(bs)

        with pytest.raises(ValidationError, match="Can only run from wild battles"):
            await battle_service.attempt_run(session, manager, initiator_id)

    async def test_successful_escape(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        battle_id = uuid.uuid4()
        bs = build_battle_session(
            battle_id=battle_id,
            initiator_id=initiator_id,
            battle_type=BattleType.WILD,
        )
        manager.create_session(bs)

        with (
            patch(_PATCH_END_BATTLE) as mock_end,
            patch("src.modules.battles.services.battle_service.random") as mock_random,
        ):
            mock_random.random.return_value = 0.0  # always below escape chance
            success, chance = await battle_service.attempt_run(session, manager, initiator_id)

        assert success is True
        assert chance > 0
        mock_end.assert_awaited_once()

    async def test_failed_escape(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        bs = build_battle_session(
            initiator_id=initiator_id,
            battle_type=BattleType.WILD,
        )
        manager.create_session(bs)

        with (
            patch(_PATCH_END_BATTLE) as mock_end,
            patch("src.modules.battles.services.battle_service.random") as mock_random,
        ):
            mock_random.random.return_value = 0.99  # above escape chance
            success, chance = await battle_service.attempt_run(session, manager, initiator_id)

        assert success is False
        assert chance > 0
        mock_end.assert_not_awaited()
