from __future__ import annotations

import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from src.modules.battle_challenges.routers import _send_accept_notifications
from tests.factories.battle_challenges import build_challenge_read_dto

_PATCH_GET_BOT = "src.modules.bot.state.get_bot"
_PATCH_CREATE_TASK = "asyncio.create_task"
_PATCH_SETTINGS = "src.config.settings"
_PATCH_UPDATE_FIGHTING = "src.modules.bot.notifications.update_challenge_to_fighting"
_PATCH_NOTIFY_ACCEPTED = "src.modules.bot.notifications.notify_accepted_applicant"
_PATCH_NOTIFY_DECLINED = "src.modules.bot.notifications.notify_declined_applicants"


class TestSendAcceptNotifications:
    def test_returns_early_when_bot_is_none(self) -> None:
        """When get_bot returns None, no notifications are sent."""
        request = MagicMock()
        challenge = build_challenge_read_dto()
        accepted_id = uuid.uuid4()

        with (
            patch(_PATCH_GET_BOT, return_value=None),
            patch(_PATCH_CREATE_TASK) as mock_create_task,
        ):
            _send_accept_notifications(request, challenge, accepted_id, [])

        mock_create_task.assert_not_called()

    def test_deep_link_url_generation(self) -> None:
        """Deep-link URL uses bot_username and challenge.id."""
        request = MagicMock()
        bot = AsyncMock()
        challenge_id = uuid.uuid4()
        challenge = build_challenge_read_dto(id=challenge_id, inline_message_id="msg_123")
        accepted_id = uuid.uuid4()

        created_coros: list[object] = []

        def capture_task(coro: object) -> MagicMock:
            created_coros.append(coro)
            return MagicMock()

        mock_settings = MagicMock()
        mock_settings.telegram.bot_username = "mybot"

        with (
            patch(_PATCH_GET_BOT, return_value=bot),
            patch(_PATCH_CREATE_TASK, side_effect=capture_task),
            patch(_PATCH_SETTINGS, mock_settings),
            patch(_PATCH_UPDATE_FIGHTING, new_callable=AsyncMock) as mock_update,
            patch(_PATCH_NOTIFY_ACCEPTED, new_callable=AsyncMock),
            patch(_PATCH_NOTIFY_DECLINED, new_callable=AsyncMock),
        ):
            _send_accept_notifications(request, challenge, accepted_id, [])

            assert len(created_coros) == 1
            loop = asyncio.new_event_loop()
            try:
                loop.run_until_complete(created_coros[0])  # type: ignore[arg-type]
            finally:
                loop.close()

            expected_url = f"https://t.me/mybot/game?startapp=battle_{challenge_id}"
            mock_update.assert_awaited_once_with(bot, "msg_123", expected_url)

    def test_exception_logging_in_fire_and_forget(self) -> None:
        """Exceptions in the async notification task are logged, not raised."""
        request = MagicMock()
        bot = AsyncMock()
        challenge = build_challenge_read_dto(inline_message_id="msg_1")
        accepted_id = uuid.uuid4()

        created_coros: list[object] = []

        def capture_task(coro: object) -> MagicMock:
            created_coros.append(coro)
            return MagicMock()

        mock_settings = MagicMock()
        mock_settings.telegram.bot_username = "testbot"

        with (
            patch(_PATCH_GET_BOT, return_value=bot),
            patch(_PATCH_CREATE_TASK, side_effect=capture_task),
            patch(_PATCH_SETTINGS, mock_settings),
            patch(
                _PATCH_UPDATE_FIGHTING,
                new_callable=AsyncMock,
                side_effect=RuntimeError("telegram error"),
            ),
            patch("src.modules.battle_challenges.routers.logger") as mock_logger,
        ):
            _send_accept_notifications(request, challenge, accepted_id, [])

            assert len(created_coros) == 1
            loop = asyncio.new_event_loop()
            try:
                loop.run_until_complete(created_coros[0])  # type: ignore[arg-type]
            finally:
                loop.close()

            mock_logger.exception.assert_called_once_with("Failed to send battle challenge notifications")
