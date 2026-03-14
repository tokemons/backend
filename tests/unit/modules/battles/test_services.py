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
        event_bus = AsyncMock()

        dto = SubmitActionDTO(action="attack", move_id=uuid.uuid4())

        with pytest.raises(NotFoundError, match="No active battle found"):
            await battle_service.submit_action(session, manager, event_bus, uuid.uuid4(), dto)

    async def test_pvp_stores_initiator_action_waits_for_opponent(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()
        event_bus = AsyncMock()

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
            result = await battle_service.submit_action(session, manager, event_bus, initiator_id, dto)

        assert result is None
        assert bs.initiator_action is not None
        assert bs.initiator_action.action == BattleAction.ATTACK

    async def test_pvp_stores_opponent_action(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()
        event_bus = AsyncMock()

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
            result = await battle_service.submit_action(session, manager, event_bus, opponent_id, dto)

        assert result is None
        assert bs.opponent_action is not None
        assert bs.opponent_action.action == BattleAction.ATTACK

    async def test_wild_auto_generates_opponent_and_resolves(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()
        event_bus = AsyncMock()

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
            result = await battle_service.submit_action(session, manager, event_bus, initiator_id, dto)

        assert result is not None
        assert result.battle_ended is False
        turn_repo.save.assert_awaited_once()

    async def test_both_actions_resolve_turn_pvp(self) -> None:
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
            result = await battle_service.submit_action(session, manager, event_bus, initiator_id, dto)

        assert result is not None
        turn_repo.save.assert_awaited_once()

    async def test_battle_end_calls_end_battle(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()
        event_bus = AsyncMock()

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
            result = await battle_service.submit_action(session, manager, event_bus, initiator_id, dto)

        assert result is not None
        assert result.battle_ended is True
        mock_end.assert_awaited_once()

    async def test_battle_end_emits_battle_completed_event(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()
        event_bus = AsyncMock()
        event_bus.emit = AsyncMock()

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
            patch(_PATCH_END_BATTLE),
        ):
            result = await battle_service.submit_action(session, manager, event_bus, initiator_id, dto)

        assert result is not None
        assert result.battle_ended is True
        event_bus.emit.assert_awaited_once()
        emitted_event = event_bus.emit.call_args[0][0]
        assert emitted_event.battle_id == battle_id
        assert emitted_event.winner_character_id == initiator_id
        assert emitted_event.loser_character_id == opponent_id

    async def test_non_participant_raises(self) -> None:
        session = AsyncMock()
        manager = BattleSessionManager()
        event_bus = AsyncMock()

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
            await battle_service.submit_action(session, manager, event_bus, outsider_id, dto)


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


_PATCH_CREATURE_MOVE_REPO = "src.modules.battles.services.battle_service.CreatureMoveRepository"
_PATCH_MOVE_REPO = "src.modules.battles.services.battle_service.MoveRepository"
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


# ── Get Creature ID for Participant ──


class TestGetCreatureIdForParticipant:
    def test_returns_initiator_creature_id(self) -> None:
        initiator_id = uuid.uuid4()
        bs = build_battle_session(initiator_id=initiator_id)

        result = battle_service._get_creature_id_for_participant(bs, initiator_id)

        assert bs.initiator_state is not None
        assert result == bs.initiator_state.creature_id

    def test_returns_opponent_creature_id(self) -> None:
        opponent_id = uuid.uuid4()
        bs = build_battle_session(opponent_id=opponent_id)

        result = battle_service._get_creature_id_for_participant(bs, opponent_id)

        assert bs.opponent_state is not None
        assert result == bs.opponent_state.creature_id

    def test_raises_validation_error_when_initiator_state_is_none(self) -> None:
        initiator_id = uuid.uuid4()
        bs = build_battle_session(initiator_id=initiator_id)
        bs.initiator_state = None

        with pytest.raises(ValidationError, match="Invalid battle state"):
            battle_service._get_creature_id_for_participant(bs, initiator_id)

    def test_raises_validation_error_when_opponent_state_is_none(self) -> None:
        opponent_id = uuid.uuid4()
        bs = build_battle_session(opponent_id=opponent_id)
        bs.opponent_state = None

        with pytest.raises(ValidationError, match="Invalid battle state"):
            battle_service._get_creature_id_for_participant(bs, opponent_id)

    def test_raises_not_found_error_for_non_participant(self) -> None:
        bs = build_battle_session()
        outsider_id = uuid.uuid4()

        with pytest.raises(NotFoundError, match="not a participant"):
            battle_service._get_creature_id_for_participant(bs, outsider_id)


# ── Build Battle State Payload ──


class TestBuildBattleStatePayload:
    async def test_initiator_sees_own_moves(self) -> None:
        session = AsyncMock()
        initiator_id = uuid.uuid4()
        bs = build_battle_session(initiator_id=initiator_id, battle_type=BattleType.PVP)

        creature_move = MagicMock()
        creature_move.move_id = uuid.uuid4()
        creature_move.current_pp = 5
        creature_move.max_pp = 10

        move = MagicMock()
        move.id = creature_move.move_id
        move.name = "Fireball"
        move.move_type = "fire"
        move.category = "special"
        move.power = 90

        creature_move_repo = AsyncMock()
        creature_move_repo.get_by_creature.return_value = [creature_move]

        move_repo = AsyncMock()
        move_repo.get_by_ids.return_value = [move]

        with (
            patch(_PATCH_CREATURE_MOVE_REPO, return_value=creature_move_repo),
            patch(_PATCH_MOVE_REPO, return_value=move_repo),
        ):
            result = await battle_service.build_battle_state_payload(session, bs, initiator_id)

        assert result["your_creature"]["moves"] is not None  # type: ignore[index]
        assert len(result["your_creature"]["moves"]) == 1  # type: ignore[index]
        assert result["your_creature"]["moves"][0]["name"] == "Fireball"  # type: ignore[index]
        assert result["opponent_creature"]["moves"] is None  # type: ignore[index]

    async def test_opponent_sees_no_moves(self) -> None:
        session = AsyncMock()
        initiator_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        bs = build_battle_session(
            initiator_id=initiator_id,
            opponent_id=opponent_id,
            battle_type=BattleType.PVP,
        )

        creature_move_repo = AsyncMock()
        creature_move_repo.get_by_creature.return_value = []

        with patch(_PATCH_CREATURE_MOVE_REPO, return_value=creature_move_repo):
            result = await battle_service.build_battle_state_payload(session, bs, opponent_id)

        assert result["your_creature"]["moves"] == []  # type: ignore[index]
        assert result["opponent_creature"]["moves"] is None  # type: ignore[index]

    async def test_raises_when_state_is_none(self) -> None:
        session = AsyncMock()
        initiator_id = uuid.uuid4()
        bs = build_battle_session(initiator_id=initiator_id)
        bs.initiator_state = None

        with pytest.raises(ValidationError, match="Invalid battle state"):
            await battle_service.build_battle_state_payload(session, bs, initiator_id)


# ── Forfeit (opponent forfeits ─ line 273) ──


class TestForfeitBattleOpponentForfeits:
    async def test_opponent_forfeits_initiator_wins(self) -> None:
        """Line 273: when opponent forfeits, winner_id = initiator_id."""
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

        expected = _make_battle_read_dto(
            id=battle_id,
            status=BattleStatus.FORFEIT,
            winner_character_id=initiator_id,
        )

        with (
            patch(_PATCH_END_BATTLE) as mock_end,
            patch(_PATCH_GET_DETAILS, return_value=expected),
        ):
            result = await battle_service.forfeit_battle(session, manager, event_bus, opponent_id)

        # The opponent forfeits, so the initiator should win
        mock_end.assert_awaited_once_with(session, manager, bs, initiator_id, BattleStatus.FORFEIT)
        event_bus.emit.assert_awaited_once()
        assert result == expected


# ── Attempt Run with invalid battle state (lines 319-320) ──


class TestAttemptRunInvalidState:
    async def test_invalid_initiator_state_raises(self) -> None:
        """Lines 318-320: initiator_state is None raises ValidationError."""
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        bs = build_battle_session(
            initiator_id=initiator_id,
            battle_type=BattleType.WILD,
        )
        bs.initiator_state = None
        manager.create_session(bs)

        with pytest.raises(ValidationError, match="Invalid battle state"):
            await battle_service.attempt_run(session, manager, initiator_id)

    async def test_invalid_opponent_state_raises(self) -> None:
        """Lines 318-320: opponent_state is None raises ValidationError."""
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        bs = build_battle_session(
            initiator_id=initiator_id,
            battle_type=BattleType.WILD,
        )
        bs.opponent_state = None
        manager.create_session(bs)

        with pytest.raises(ValidationError, match="Invalid battle state"):
            await battle_service.attempt_run(session, manager, initiator_id)


# ── _end_battle (lines 352-367) ──

_PATCH_PERSIST_HP = "src.modules.battles.services.battle_service._persist_creature_hp"


class TestEndBattle:
    async def test_updates_battle_and_removes_session(self) -> None:
        """Lines 352-367: _end_battle updates DB, persists HP, removes session."""
        session = AsyncMock()
        manager = BattleSessionManager()

        initiator_id = uuid.uuid4()
        winner_id = uuid.uuid4()
        battle_id = uuid.uuid4()

        bs = build_battle_session(
            battle_id=battle_id,
            initiator_id=initiator_id,
        )
        manager.create_session(bs)

        battle_model = _make_battle_model(id=battle_id)
        battle_repo = AsyncMock()
        battle_repo.get_by_id.return_value = battle_model
        battle_repo.save.return_value = MagicMock()

        with (
            patch(_PATCH_BATTLE_REPO, return_value=battle_repo),
            patch(_PATCH_PERSIST_HP) as mock_persist,
        ):
            await battle_service._end_battle(session, manager, bs, winner_id, BattleStatus.FINISHED)

        assert battle_model.status == BattleStatus.FINISHED
        assert battle_model.winner_character_id == winner_id
        assert battle_model.ended_at is not None
        mock_persist.assert_awaited_once_with(session, bs)
        assert manager.get_session(battle_id) is None

    async def test_battle_not_found_returns_early(self) -> None:
        """Lines 354-355: battle not found in DB returns early without error."""
        session = AsyncMock()
        manager = BattleSessionManager()

        bs = build_battle_session()
        manager.create_session(bs)

        battle_repo = AsyncMock()
        battle_repo.get_by_id.return_value = None

        with (
            patch(_PATCH_BATTLE_REPO, return_value=battle_repo),
            patch(_PATCH_PERSIST_HP) as mock_persist,
        ):
            await battle_service._end_battle(session, manager, bs, None, BattleStatus.CANCELLED)

        mock_persist.assert_not_awaited()


# ── _persist_creature_hp (lines 375-396) ──


class TestPersistCreatureHp:
    async def test_persists_initiator_hp(self) -> None:
        """Lines 379-386: persists initiator creature HP back to DB."""
        session = AsyncMock()
        initiator_id = uuid.uuid4()
        creature_id = uuid.uuid4()

        init_state = build_creature_battle_state(
            creature_id=creature_id,
            owner_character_id=initiator_id,
            current_hp=42,
        )
        bs = build_battle_session(
            initiator_id=initiator_id,
            battle_type=BattleType.WILD,
            initiator_state=init_state,
        )

        # Mock the DB query for initiator creature
        creature_mock = MagicMock()
        creature_mock.current_hp = 100
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = creature_mock
        session.execute = AsyncMock(return_value=mock_result)

        await battle_service._persist_creature_hp(session, bs)

        assert creature_mock.current_hp == 42

    async def test_persists_pvp_opponent_hp(self) -> None:
        """Lines 389-396: persists opponent HP for PVP (non-wild) battles."""
        session = AsyncMock()
        initiator_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        init_creature_id = uuid.uuid4()
        opp_creature_id = uuid.uuid4()

        init_state = build_creature_battle_state(
            creature_id=init_creature_id,
            owner_character_id=initiator_id,
            current_hp=30,
        )
        opp_state = build_creature_battle_state(
            creature_id=opp_creature_id,
            owner_character_id=opponent_id,
            current_hp=55,
        )
        bs = build_battle_session(
            initiator_id=initiator_id,
            opponent_id=opponent_id,
            battle_type=BattleType.PVP,
            initiator_state=init_state,
            opponent_state=opp_state,
        )

        # Two queries: one for initiator, one for opponent
        init_creature = MagicMock()
        init_creature.current_hp = 100
        opp_creature = MagicMock()
        opp_creature.current_hp = 100

        result_1 = MagicMock()
        result_1.scalar_one_or_none.return_value = init_creature
        result_2 = MagicMock()
        result_2.scalar_one_or_none.return_value = opp_creature
        session.execute = AsyncMock(side_effect=[result_1, result_2])

        await battle_service._persist_creature_hp(session, bs)

        assert init_creature.current_hp == 30
        assert opp_creature.current_hp == 55

    async def test_wild_battle_skips_opponent_hp(self) -> None:
        """Line 389: wild battles skip opponent HP persist."""
        session = AsyncMock()
        initiator_id = uuid.uuid4()

        init_state = build_creature_battle_state(
            owner_character_id=initiator_id,
            current_hp=50,
        )
        opp_state = build_creature_battle_state(current_hp=0)
        bs = build_battle_session(
            initiator_id=initiator_id,
            battle_type=BattleType.WILD,
            initiator_state=init_state,
            opponent_state=opp_state,
        )

        creature_mock = MagicMock()
        creature_mock.current_hp = 100
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = creature_mock
        session.execute = AsyncMock(return_value=mock_result)

        await battle_service._persist_creature_hp(session, bs)

        # Only one execute call (for initiator), not two
        assert session.execute.await_count == 1
        assert creature_mock.current_hp == 50

    async def test_creature_not_found_in_db(self) -> None:
        """Lines 385/395: creature not found in DB does not crash."""
        session = AsyncMock()
        init_state = build_creature_battle_state(current_hp=50)
        bs = build_battle_session(
            battle_type=BattleType.WILD,
            initiator_state=init_state,
        )

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        session.execute = AsyncMock(return_value=mock_result)

        # Should not raise
        await battle_service._persist_creature_hp(session, bs)


# ── build_battle_state_payload move not found (line 483) ──


class TestBuildBattleStatePayloadMoveNotFound:
    async def test_skips_move_when_not_in_map(self) -> None:
        """Line 483: move not found in move_map is skipped (continue)."""
        session = AsyncMock()
        initiator_id = uuid.uuid4()
        bs = build_battle_session(initiator_id=initiator_id, battle_type=BattleType.PVP)

        # creature_move references a move_id, but move_map won't have it
        creature_move = MagicMock()
        creature_move.move_id = uuid.uuid4()
        creature_move.current_pp = 5
        creature_move.max_pp = 10

        creature_move_repo = AsyncMock()
        creature_move_repo.get_by_creature.return_value = [creature_move]

        move_repo = AsyncMock()
        move_repo.get_by_ids.return_value = []  # empty — no matching move

        with (
            patch(_PATCH_CREATURE_MOVE_REPO, return_value=creature_move_repo),
            patch(_PATCH_MOVE_REPO, return_value=move_repo),
        ):
            result = await battle_service.build_battle_state_payload(session, bs, initiator_id)

        # The move should be skipped, resulting in empty moves list
        assert result["your_creature"]["moves"] == []  # type: ignore[index]


class TestBuildBattleStatePayloadEntryEvents:
    async def test_empty_entry_events_returns_empty_list(self) -> None:
        """entry_events=[] returns [] not None in payload."""
        session = AsyncMock()
        initiator_id = uuid.uuid4()
        bs = build_battle_session(initiator_id=initiator_id, battle_type=BattleType.PVP)

        creature_move_repo = AsyncMock()
        creature_move_repo.get_by_creature.return_value = []

        with patch(_PATCH_CREATURE_MOVE_REPO, return_value=creature_move_repo):
            result = await battle_service.build_battle_state_payload(session, bs, initiator_id, entry_events=[])

        assert result["entry_events"] == []

    async def test_no_entry_events_defaults_to_empty_list(self) -> None:
        """entry_events not passed defaults to [] in payload."""
        session = AsyncMock()
        initiator_id = uuid.uuid4()
        bs = build_battle_session(initiator_id=initiator_id, battle_type=BattleType.PVP)

        creature_move_repo = AsyncMock()
        creature_move_repo.get_by_creature.return_value = []

        with patch(_PATCH_CREATURE_MOVE_REPO, return_value=creature_move_repo):
            result = await battle_service.build_battle_state_payload(session, bs, initiator_id)

        assert result["entry_events"] == []
