from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

from src.core.ws.models import WSMessage
from src.modules.battles import ws_handler
from src.modules.battles.engine.state import BattleSession, TurnResult


@asynccontextmanager
async def _fake_scope(session_mock: AsyncMock) -> AsyncIterator[AsyncMock]:
    scope = AsyncMock()
    scope.get = AsyncMock(return_value=session_mock)
    yield scope


def _make_container_mock(session_mock: AsyncMock) -> MagicMock:
    """Create a mock AsyncContainer that yields a request scope with a session."""
    return MagicMock(side_effect=lambda: _fake_scope(session_mock))


_PATCH_BATTLE_SERVICE = "src.modules.battles.ws_handler.battle_service"
_PATCH_SESSION_MANAGER = "src.modules.battles.ws_handler.battle_session_manager"
_PATCH_CONNECTION_MANAGER = "src.modules.battles.ws_handler.connection_manager"


class TestHandleRouting:
    async def test_routes_battle_action(self) -> None:
        char_id = uuid.uuid4()
        message = WSMessage(
            type="battle.action",
            payload={"action": "attack"},
        )
        ws = AsyncMock()
        container = _make_container_mock(AsyncMock())

        with patch.object(ws_handler, "_handle_action", new_callable=AsyncMock) as mock_action:
            await ws_handler.handle(char_id, message, ws, container)
            mock_action.assert_awaited_once()

    async def test_routes_battle_forfeit(self) -> None:
        char_id = uuid.uuid4()
        message = WSMessage(type="battle.forfeit", payload={})
        ws = AsyncMock()
        container = _make_container_mock(AsyncMock())

        with patch.object(ws_handler, "_handle_forfeit", new_callable=AsyncMock) as mock_forfeit:
            await ws_handler.handle(char_id, message, ws, container)
            mock_forfeit.assert_awaited_once()

    async def test_routes_battle_run(self) -> None:
        char_id = uuid.uuid4()
        message = WSMessage(type="battle.run", payload={})
        ws = AsyncMock()
        container = _make_container_mock(AsyncMock())

        with patch.object(ws_handler, "_handle_run", new_callable=AsyncMock) as mock_run:
            await ws_handler.handle(char_id, message, ws, container)
            mock_run.assert_awaited_once()

    async def test_unknown_type_sends_error(self) -> None:
        char_id = uuid.uuid4()
        message = WSMessage(type="battle.unknown_cmd", payload={})
        ws = AsyncMock()
        container = _make_container_mock(AsyncMock())

        await ws_handler.handle(char_id, message, ws, container)
        ws.send_text.assert_awaited_once()
        sent = ws.send_text.call_args[0][0]
        assert "UNKNOWN_BATTLE_TYPE" in sent


class TestHandleAction:
    async def test_action_waiting(self) -> None:
        char_id = uuid.uuid4()
        message = WSMessage(
            type="battle.action",
            payload={"action": "attack"},
            request_id="req-1",
        )
        ws = AsyncMock()
        ws.app = MagicMock()
        ws.app.state.event_bus = AsyncMock()
        session = AsyncMock()
        container = _make_container_mock(session)

        mock_battle_session = MagicMock()
        mock_battle_session.initiator_id = char_id
        mock_battle_session.opponent_id = uuid.uuid4()

        with (
            patch(_PATCH_BATTLE_SERVICE) as mock_service,
            patch(_PATCH_SESSION_MANAGER) as mock_mgr,
            patch(_PATCH_CONNECTION_MANAGER) as mock_conn,
        ):
            mock_conn.send_to = AsyncMock()
            mock_mgr.get_session_for_character.return_value = mock_battle_session
            mock_service.submit_action = AsyncMock(return_value=None)

            await ws_handler._handle_action(char_id, message, ws, container)

        session.commit.assert_awaited_once()
        ws.send_text.assert_awaited()
        sent = ws.send_text.call_args[0][0]
        assert "battle.waiting" in sent

    async def test_action_resolved(self) -> None:
        char_id = uuid.uuid4()
        message = WSMessage(
            type="battle.action",
            payload={"action": "attack"},
        )
        ws = AsyncMock()
        ws.app = MagicMock()
        ws.app.state.event_bus = AsyncMock()
        session = AsyncMock()
        container = _make_container_mock(session)

        mock_battle_session = MagicMock()
        mock_battle_session.initiator_id = char_id
        mock_battle_session.opponent_id = uuid.uuid4()
        mock_battle_session.turn_number = 1

        turn_result = TurnResult(events=[], battle_ended=False)

        with (
            patch(_PATCH_BATTLE_SERVICE) as mock_service,
            patch(_PATCH_SESSION_MANAGER) as mock_mgr,
            patch(_PATCH_CONNECTION_MANAGER) as mock_conn,
        ):
            mock_conn.send_to = AsyncMock()
            mock_mgr.get_session_for_character.return_value = mock_battle_session
            mock_service.submit_action = AsyncMock(return_value=turn_result)

            await ws_handler._handle_action(char_id, message, ws, container)

        session.commit.assert_awaited_once()
        ws.send_text.assert_awaited()
        sent = ws.send_text.call_args[0][0]
        assert "battle.turn_result" in sent

    async def test_invalid_payload_sends_error(self) -> None:
        char_id = uuid.uuid4()
        message = WSMessage(type="battle.action", payload={"invalid": True})
        ws = AsyncMock()
        container = _make_container_mock(AsyncMock())

        await ws_handler._handle_action(char_id, message, ws, container)

        ws.send_text.assert_awaited_once()
        sent = ws.send_text.call_args[0][0]
        assert "INVALID_PAYLOAD" in sent


class TestHandleRun:
    async def test_run_success(self) -> None:
        char_id = uuid.uuid4()
        message = WSMessage(type="battle.run", payload={}, request_id="r1")
        ws = AsyncMock()
        session = AsyncMock()
        container = _make_container_mock(session)

        with patch(_PATCH_BATTLE_SERVICE) as mock_service:
            mock_service.attempt_run = AsyncMock(return_value=(True, 0.75))
            await ws_handler._handle_run(char_id, message, ws, container)

        session.commit.assert_awaited_once()
        ws.send_text.assert_awaited_once()
        sent = ws.send_text.call_args[0][0]
        assert "battle.escape_result" in sent
        assert "true" in sent.lower()

    async def test_run_failure(self) -> None:
        char_id = uuid.uuid4()
        message = WSMessage(type="battle.run", payload={})
        ws = AsyncMock()
        session = AsyncMock()
        container = _make_container_mock(session)

        with patch(_PATCH_BATTLE_SERVICE) as mock_service:
            mock_service.attempt_run = AsyncMock(return_value=(False, 0.3))
            await ws_handler._handle_run(char_id, message, ws, container)

        session.commit.assert_not_awaited()
        ws.send_text.assert_awaited_once()


class TestHandleActionTurnTimer:
    async def test_action_resolved_restarts_turn_timer_when_battle_continues(self) -> None:
        char_id = uuid.uuid4()
        message = WSMessage(type="battle.action", payload={"action": "attack"})
        ws = AsyncMock()
        ws.app = MagicMock()
        ws.app.state.event_bus = AsyncMock()
        session = AsyncMock()
        container = _make_container_mock(session)

        battle_session = MagicMock(spec=BattleSession)
        battle_session.initiator_id = char_id
        battle_session.opponent_id = uuid.uuid4()
        battle_session.turn_number = 1
        battle_session.battle_id = uuid.uuid4()

        turn_result = TurnResult(events=[], battle_ended=False)

        turn_timer = MagicMock()
        ws.app.state.turn_timer = turn_timer

        with (
            patch(_PATCH_BATTLE_SERVICE) as mock_service,
            patch(_PATCH_SESSION_MANAGER) as mock_mgr,
            patch(_PATCH_CONNECTION_MANAGER) as mock_conn,
        ):
            mock_conn.send_to = AsyncMock()
            mock_mgr.get_session_for_character.return_value = battle_session
            mock_service.submit_action = AsyncMock(return_value=turn_result)

            await ws_handler._handle_action(char_id, message, ws, container)

        turn_timer.start.assert_called_once_with(battle_session.battle_id)
        turn_timer.cancel.assert_not_called()

    async def test_action_resolved_cancels_turn_timer_when_battle_ends(self) -> None:
        char_id = uuid.uuid4()
        message = WSMessage(type="battle.action", payload={"action": "attack"})
        ws = AsyncMock()
        ws.app = MagicMock()
        ws.app.state.event_bus = AsyncMock()
        session = AsyncMock()
        container = _make_container_mock(session)

        battle_session = MagicMock(spec=BattleSession)
        battle_session.initiator_id = char_id
        battle_session.opponent_id = uuid.uuid4()
        battle_session.turn_number = 1
        battle_session.battle_id = uuid.uuid4()

        turn_result = TurnResult(events=[], battle_ended=True, winner_character_id=char_id)

        turn_timer = MagicMock()
        ws.app.state.turn_timer = turn_timer

        with (
            patch(_PATCH_BATTLE_SERVICE) as mock_service,
            patch(_PATCH_SESSION_MANAGER) as mock_mgr,
            patch(_PATCH_CONNECTION_MANAGER) as mock_conn,
        ):
            mock_conn.send_to = AsyncMock()
            mock_mgr.get_session_for_character.return_value = battle_session
            mock_service.submit_action = AsyncMock(return_value=turn_result)

            await ws_handler._handle_action(char_id, message, ws, container)

        turn_timer.cancel.assert_called_once_with(battle_session.battle_id)
        turn_timer.start.assert_not_called()


class TestHandleForfeit:
    async def test_forfeit_success(self) -> None:
        char_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        message = WSMessage(type="battle.forfeit", payload={})
        ws = AsyncMock()
        ws.app = MagicMock()
        ws.app.state.event_bus = AsyncMock()
        session = AsyncMock()
        container = _make_container_mock(session)

        mock_battle_session = MagicMock()
        mock_battle_session.initiator_id = char_id
        mock_battle_session.opponent_id = opponent_id

        mock_result = MagicMock()
        mock_result.id = uuid.uuid4()
        mock_result.status = "forfeit"
        mock_result.winner_character_id = opponent_id

        with (
            patch(_PATCH_BATTLE_SERVICE) as mock_service,
            patch(_PATCH_SESSION_MANAGER) as mock_mgr,
            patch(_PATCH_CONNECTION_MANAGER) as mock_conn,
        ):
            mock_conn.send_to = AsyncMock()
            mock_mgr.get_session_for_character.return_value = mock_battle_session
            mock_service.forfeit_battle = AsyncMock(return_value=mock_result)

            await ws_handler._handle_forfeit(char_id, message, ws, container)

        session.commit.assert_awaited_once()
        ws.send_text.assert_awaited()
        sent = ws.send_text.call_args[0][0]
        assert "battle.forfeit_result" in sent

    async def test_forfeit_cancels_turn_timer(self) -> None:
        char_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        battle_id = uuid.uuid4()
        message = WSMessage(type="battle.forfeit", payload={})
        ws = AsyncMock()
        ws.app = MagicMock()
        ws.app.state.event_bus = AsyncMock()
        turn_timer = MagicMock()
        ws.app.state.turn_timer = turn_timer
        session = AsyncMock()
        container = _make_container_mock(session)

        mock_battle_session = MagicMock()
        mock_battle_session.initiator_id = char_id
        mock_battle_session.opponent_id = opponent_id
        mock_battle_session.battle_id = battle_id

        mock_result = MagicMock()
        mock_result.id = uuid.uuid4()
        mock_result.status = "forfeit"
        mock_result.winner_character_id = opponent_id

        with (
            patch(_PATCH_BATTLE_SERVICE) as mock_service,
            patch(_PATCH_SESSION_MANAGER) as mock_mgr,
            patch(_PATCH_CONNECTION_MANAGER) as mock_conn,
        ):
            mock_conn.send_to = AsyncMock()
            mock_mgr.get_session_for_character.return_value = mock_battle_session
            mock_service.forfeit_battle = AsyncMock(return_value=mock_result)

            await ws_handler._handle_forfeit(char_id, message, ws, container)

        turn_timer.cancel.assert_called_once_with(battle_id)


class TestSendBattleStart:
    async def test_sends_start_message_to_both_participants(self) -> None:
        initiator_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        battle_id = uuid.uuid4()

        battle_read = MagicMock()
        battle_read.id = battle_id

        battle_result = MagicMock()
        battle_result.battle = battle_read
        battle_result.entry_events = []

        session = AsyncMock()
        mock_bs = MagicMock(spec=BattleSession)

        with (
            patch(_PATCH_SESSION_MANAGER) as mock_mgr,
            patch(_PATCH_CONNECTION_MANAGER) as mock_conn,
            patch(_PATCH_BATTLE_SERVICE) as mock_service,
        ):
            mock_mgr.get_session.return_value = mock_bs
            mock_conn.is_connected.return_value = True
            mock_conn.send_to = AsyncMock()
            mock_service.build_battle_state_payload = AsyncMock(return_value={"test": True})

            await ws_handler.send_battle_start(battle_result, initiator_id, opponent_id, session)

        assert mock_conn.send_to.await_count == 2
        assert mock_service.build_battle_state_payload.await_count == 2

    async def test_skips_disconnected_participant(self) -> None:
        initiator_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        battle_id = uuid.uuid4()

        battle_read = MagicMock()
        battle_read.id = battle_id

        battle_result = MagicMock()
        battle_result.battle = battle_read
        battle_result.entry_events = []

        session = AsyncMock()
        mock_bs = MagicMock(spec=BattleSession)

        with (
            patch(_PATCH_SESSION_MANAGER) as mock_mgr,
            patch(_PATCH_CONNECTION_MANAGER) as mock_conn,
            patch(_PATCH_BATTLE_SERVICE) as mock_service,
        ):
            mock_mgr.get_session.return_value = mock_bs
            mock_conn.is_connected.side_effect = lambda cid: cid == initiator_id
            mock_conn.send_to = AsyncMock()
            mock_service.build_battle_state_payload = AsyncMock(return_value={"test": True})

            await ws_handler.send_battle_start(battle_result, initiator_id, opponent_id, session)

        assert mock_conn.send_to.await_count == 1
        assert mock_service.build_battle_state_payload.await_count == 1

    async def test_returns_early_when_no_session(self) -> None:
        initiator_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        battle_id = uuid.uuid4()

        battle_read = MagicMock()
        battle_read.id = battle_id

        battle_result = MagicMock()
        battle_result.battle = battle_read
        battle_result.entry_events = []

        session = AsyncMock()

        with (
            patch(_PATCH_SESSION_MANAGER) as mock_mgr,
            patch(_PATCH_CONNECTION_MANAGER) as mock_conn,
        ):
            mock_mgr.get_session.return_value = None
            mock_conn.send_to = AsyncMock()

            await ws_handler.send_battle_start(battle_result, initiator_id, opponent_id, session)

        mock_conn.send_to.assert_not_awaited()


# ── _handle_action exception path (lines 64-66) ──


class TestHandleActionException:
    async def test_action_exception_sends_error(self) -> None:
        """Lines 64-66: submit_action raises exception, sends ACTION_FAILED error."""
        char_id = uuid.uuid4()
        message = WSMessage(
            type="battle.action",
            payload={"action": "attack"},
            request_id="req-err",
        )
        ws = AsyncMock()
        ws.app = MagicMock()
        ws.app.state.event_bus = AsyncMock()
        session = AsyncMock()
        container = _make_container_mock(session)

        mock_battle_session = MagicMock()

        with (
            patch(_PATCH_BATTLE_SERVICE) as mock_service,
            patch(_PATCH_SESSION_MANAGER) as mock_mgr,
        ):
            mock_mgr.get_session_for_character.return_value = mock_battle_session
            mock_service.submit_action = AsyncMock(side_effect=Exception("battle error"))

            await ws_handler._handle_action(char_id, message, ws, container)

        ws.send_text.assert_awaited_once()
        sent = ws.send_text.call_args[0][0]
        assert "ACTION_FAILED" in sent


# ── _handle_forfeit exception path (lines 95-97) ──


class TestHandleForfeitException:
    async def test_forfeit_exception_sends_error(self) -> None:
        """Lines 95-97: forfeit_battle raises exception, sends FORFEIT_FAILED error."""
        char_id = uuid.uuid4()
        message = WSMessage(type="battle.forfeit", payload={}, request_id="req-f")
        ws = AsyncMock()
        ws.app = MagicMock()
        ws.app.state.event_bus = AsyncMock()
        session = AsyncMock()
        container = _make_container_mock(session)

        with (
            patch(_PATCH_BATTLE_SERVICE) as mock_service,
            patch(_PATCH_SESSION_MANAGER) as mock_mgr,
        ):
            mock_mgr.get_session_for_character.return_value = MagicMock()
            mock_service.forfeit_battle = AsyncMock(side_effect=Exception("forfeit fail"))

            await ws_handler._handle_forfeit(char_id, message, ws, container)

        ws.send_text.assert_awaited_once()
        sent = ws.send_text.call_args[0][0]
        assert "FORFEIT_FAILED" in sent


# ── _handle_run exception path (lines 140-142) ──


class TestHandleRunException:
    async def test_run_exception_sends_error(self) -> None:
        """Lines 140-142: attempt_run raises exception, sends RUN_FAILED error."""
        char_id = uuid.uuid4()
        message = WSMessage(type="battle.run", payload={}, request_id="req-r")
        ws = AsyncMock()
        session = AsyncMock()
        container = _make_container_mock(session)

        with patch(_PATCH_BATTLE_SERVICE) as mock_service:
            mock_service.attempt_run = AsyncMock(side_effect=Exception("run fail"))

            await ws_handler._handle_run(char_id, message, ws, container)

        ws.send_text.assert_awaited_once()
        sent = ws.send_text.call_args[0][0]
        assert "RUN_FAILED" in sent


# ── _send_waiting opponent notification (lines 170-174) ──


class TestSendWaitingOpponentNotification:
    async def test_notifies_opponent_when_connected(self) -> None:
        """Lines 169-177: sends opponent_ready to opponent via connection_manager."""
        char_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        ws = AsyncMock()

        battle_session = MagicMock(spec=BattleSession)
        battle_session.initiator_id = char_id
        battle_session.opponent_id = opponent_id
        battle_session.battle_id = uuid.uuid4()

        with patch(_PATCH_CONNECTION_MANAGER) as mock_conn:
            mock_conn.send_to = AsyncMock()
            await ws_handler._send_waiting(char_id, battle_session, ws, "req-1")

        ws.send_text.assert_awaited_once()
        mock_conn.send_to.assert_awaited_once()

    async def test_skips_notification_when_no_opponent(self) -> None:
        """Lines 172-173: opponent_id is None, no notification sent."""
        char_id = uuid.uuid4()
        ws = AsyncMock()

        battle_session = MagicMock(spec=BattleSession)
        battle_session.initiator_id = char_id
        battle_session.opponent_id = None
        battle_session.battle_id = uuid.uuid4()

        with patch(_PATCH_CONNECTION_MANAGER) as mock_conn:
            mock_conn.send_to = AsyncMock()
            await ws_handler._send_waiting(char_id, battle_session, ws, "req-1")

        ws.send_text.assert_awaited_once()
        mock_conn.send_to.assert_not_awaited()

    async def test_non_battle_session_skips_opponent(self) -> None:
        """Lines 169: non-BattleSession object skips opponent notification."""
        char_id = uuid.uuid4()
        ws = AsyncMock()

        with patch(_PATCH_CONNECTION_MANAGER) as mock_conn:
            mock_conn.send_to = AsyncMock()
            await ws_handler._send_waiting(char_id, None, ws, "req-1")

        ws.send_text.assert_awaited_once()
        mock_conn.send_to.assert_not_awaited()


# ── _send_turn_result not TurnResult (line 189) ──


class TestSendTurnResultNotTurnResult:
    async def test_returns_early_when_not_turn_result(self) -> None:
        """Line 188-189: result is not TurnResult, returns early."""
        char_id = uuid.uuid4()
        ws = AsyncMock()

        await ws_handler._send_turn_result(char_id, None, "not_a_turn_result", ws, "req-1")

        ws.send_text.assert_not_awaited()


# ── _send_error exception handling (lines 266-267) ──


class TestSendErrorException:
    async def test_send_error_swallows_exception(self) -> None:
        """Lines 264-267: if websocket.send_text fails, exception is caught."""
        ws = AsyncMock()
        ws.send_text.side_effect = Exception("connection closed")

        # Should not raise
        await ws_handler._send_error(ws, "TEST_CODE", "detail", "req-1")


# ── Personalized turn_result payloads (Bug 2 + Bug 5) ──


class TestSendTurnResultPersonalized:
    async def test_submitter_gets_your_creature_with_own_hp(self) -> None:
        """Each player receives your_creature with their own HP data."""
        import json

        char_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        battle_id = uuid.uuid4()
        ws = AsyncMock()

        battle_session = MagicMock(spec=BattleSession)
        battle_session.initiator_id = char_id
        battle_session.opponent_id = opponent_id
        battle_session.turn_number = 2
        battle_session.battle_id = battle_id

        # Initiator has 80 HP, opponent has 50 HP
        battle_session.initiator_state = MagicMock()
        battle_session.initiator_state.current_hp = 80
        battle_session.initiator_state.max_hp = 100
        battle_session.initiator_state.status_effect = None

        battle_session.opponent_state = MagicMock()
        battle_session.opponent_state.current_hp = 50
        battle_session.opponent_state.max_hp = 90
        battle_session.opponent_state.status_effect = None

        turn_result = TurnResult(events=[], battle_ended=False)

        with patch(_PATCH_CONNECTION_MANAGER) as mock_conn:
            mock_conn.send_to = AsyncMock()
            await ws_handler._send_turn_result(char_id, battle_session, turn_result, ws, "req-1")

        # Submitter (initiator) payload
        sent_raw = ws.send_text.call_args[0][0]
        sent = json.loads(sent_raw)
        assert sent["payload"]["your_creature"]["current_hp"] == 80
        assert sent["payload"]["opponent_creature"]["current_hp"] == 50
        assert sent["payload"]["battle_id"] == str(battle_id)

    async def test_opponent_gets_swapped_perspective(self) -> None:
        """Opponent receives swapped your_creature/opponent_creature data."""
        import json

        char_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        battle_id = uuid.uuid4()
        ws = AsyncMock()

        battle_session = MagicMock(spec=BattleSession)
        battle_session.initiator_id = char_id
        battle_session.opponent_id = opponent_id
        battle_session.turn_number = 2
        battle_session.battle_id = battle_id

        battle_session.initiator_state = MagicMock()
        battle_session.initiator_state.current_hp = 80
        battle_session.initiator_state.max_hp = 100
        battle_session.initiator_state.status_effect = None

        battle_session.opponent_state = MagicMock()
        battle_session.opponent_state.current_hp = 50
        battle_session.opponent_state.max_hp = 90
        battle_session.opponent_state.status_effect = None

        turn_result = TurnResult(events=[], battle_ended=False)

        with patch(_PATCH_CONNECTION_MANAGER) as mock_conn:
            mock_conn.send_to = AsyncMock()
            await ws_handler._send_turn_result(char_id, battle_session, turn_result, ws, "req-1")

        # Opponent payload (sent via connection_manager.send_to)
        opp_msg = mock_conn.send_to.call_args[0][1]
        opp_payload = json.loads(opp_msg.model_dump_json())["payload"]
        # Opponent's your_creature should be the opponent_state (50 HP)
        assert opp_payload["your_creature"]["current_hp"] == 50
        assert opp_payload["opponent_creature"]["current_hp"] == 80

    async def test_battle_end_includes_reason_and_battle_id(self) -> None:
        """battle.end payload includes reason and battle_id."""
        import json

        char_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        battle_id = uuid.uuid4()
        ws = AsyncMock()

        battle_session = MagicMock(spec=BattleSession)
        battle_session.initiator_id = char_id
        battle_session.opponent_id = opponent_id
        battle_session.turn_number = 3
        battle_session.battle_id = battle_id

        battle_session.initiator_state = MagicMock()
        battle_session.initiator_state.current_hp = 100
        battle_session.initiator_state.max_hp = 100
        battle_session.initiator_state.status_effect = None

        battle_session.opponent_state = MagicMock()
        battle_session.opponent_state.current_hp = 0
        battle_session.opponent_state.max_hp = 90
        battle_session.opponent_state.status_effect = None

        turn_result = TurnResult(events=[], battle_ended=True, winner_character_id=char_id)

        with patch(_PATCH_CONNECTION_MANAGER) as mock_conn:
            mock_conn.send_to = AsyncMock()
            await ws_handler._send_turn_result(char_id, battle_session, turn_result, ws, "req-1")

        # Find the battle.end message (second send_text call)
        calls = ws.send_text.call_args_list
        end_raw = calls[-1][0][0]
        end_msg = json.loads(end_raw)
        assert end_msg["type"] == "battle.end"
        assert end_msg["payload"]["reason"] == "knockout"
        assert end_msg["payload"]["battle_id"] == str(battle_id)


class TestSendWaitingBattleId:
    async def test_waiting_payload_includes_battle_id(self) -> None:
        """Waiting payload includes battle_id when BattleSession is available."""
        import json

        char_id = uuid.uuid4()
        battle_id = uuid.uuid4()
        ws = AsyncMock()

        battle_session = MagicMock(spec=BattleSession)
        battle_session.initiator_id = char_id
        battle_session.opponent_id = uuid.uuid4()
        battle_session.battle_id = battle_id

        with patch(_PATCH_CONNECTION_MANAGER) as mock_conn:
            mock_conn.send_to = AsyncMock()
            await ws_handler._send_waiting(char_id, battle_session, ws, "req-1")

        sent_raw = ws.send_text.call_args[0][0]
        sent = json.loads(sent_raw)
        assert sent["payload"]["battle_id"] == str(battle_id)

    async def test_opponent_ready_includes_battle_id(self) -> None:
        """battle.opponent_ready payload includes battle_id."""
        import json

        char_id = uuid.uuid4()
        opponent_id = uuid.uuid4()
        battle_id = uuid.uuid4()
        ws = AsyncMock()

        battle_session = MagicMock(spec=BattleSession)
        battle_session.initiator_id = char_id
        battle_session.opponent_id = opponent_id
        battle_session.battle_id = battle_id

        with patch(_PATCH_CONNECTION_MANAGER) as mock_conn:
            mock_conn.send_to = AsyncMock()
            await ws_handler._send_waiting(char_id, battle_session, ws, "req-1")

        opp_msg = mock_conn.send_to.call_args[0][1]
        opp_payload = json.loads(opp_msg.model_dump_json())["payload"]
        assert opp_payload["battle_id"] == str(battle_id)
