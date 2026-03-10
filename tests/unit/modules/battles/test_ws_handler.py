from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch

from src.core.ws.models import WSMessage
from src.modules.battles import ws_handler
from src.modules.battles.engine.state import TurnResult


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
            payload={"action": "attack", "move_power": 80, "move_type": "fire", "move_category": "physical"},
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
            payload={"action": "attack", "move_power": 80, "move_type": "fire", "move_category": "physical"},
            request_id="req-1",
        )
        ws = AsyncMock()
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

        ws.send_text.assert_awaited()
        sent = ws.send_text.call_args[0][0]
        assert "battle.waiting" in sent

    async def test_action_resolved(self) -> None:
        char_id = uuid.uuid4()
        message = WSMessage(
            type="battle.action",
            payload={"action": "attack", "move_power": 80, "move_type": "fire", "move_category": "physical"},
        )
        ws = AsyncMock()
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
