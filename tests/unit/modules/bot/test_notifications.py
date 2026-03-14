from __future__ import annotations

from unittest.mock import AsyncMock, patch

from src.modules.bot.notifications import (
    update_challenge_applicant_count,
    update_challenge_to_completed,
    update_challenge_to_expired,
    update_challenge_to_fighting,
)


class TestUpdateChallengeToExpired:
    async def test_calls_edit_message_reply_markup(self) -> None:
        bot = AsyncMock()
        await update_challenge_to_expired(bot, "inline_123", "testbot")
        bot.edit_message_reply_markup.assert_awaited_once()
        call_kwargs = bot.edit_message_reply_markup.call_args.kwargs
        assert call_kwargs["inline_message_id"] == "inline_123"

    async def test_logs_on_exception(self) -> None:
        bot = AsyncMock()
        bot.edit_message_reply_markup = AsyncMock(side_effect=RuntimeError("API error"))

        with patch("src.modules.bot.notifications.logger") as mock_logger:
            await update_challenge_to_expired(bot, "inline_123", "testbot")

        mock_logger.exception.assert_called_once()


class TestUpdateChallengeToFighting:
    async def test_calls_edit_message_reply_markup(self) -> None:
        bot = AsyncMock()
        await update_challenge_to_fighting(bot, "inline_456", "https://t.me/bot/game?startapp=battle_123")
        bot.edit_message_reply_markup.assert_awaited_once()
        call_kwargs = bot.edit_message_reply_markup.call_args.kwargs
        assert call_kwargs["inline_message_id"] == "inline_456"

    async def test_logs_on_exception(self) -> None:
        bot = AsyncMock()
        bot.edit_message_reply_markup = AsyncMock(side_effect=RuntimeError("API error"))

        with patch("src.modules.bot.notifications.logger") as mock_logger:
            await update_challenge_to_fighting(bot, "inline_456", "https://t.me/bot/game")

        mock_logger.exception.assert_called_once()


class TestUpdateChallengeToCompleted:
    async def test_calls_edit_message_reply_markup(self) -> None:
        bot = AsyncMock()
        await update_challenge_to_completed(bot, "inline_789", "testbot")
        bot.edit_message_reply_markup.assert_awaited_once()
        call_kwargs = bot.edit_message_reply_markup.call_args.kwargs
        assert call_kwargs["inline_message_id"] == "inline_789"

    async def test_logs_on_exception(self) -> None:
        bot = AsyncMock()
        bot.edit_message_reply_markup = AsyncMock(side_effect=RuntimeError("API error"))

        with patch("src.modules.bot.notifications.logger") as mock_logger:
            await update_challenge_to_completed(bot, "inline_789", "testbot")

        mock_logger.exception.assert_called_once()


class TestUpdateChallengeApplicantCount:
    async def test_calls_edit_message_reply_markup(self) -> None:
        bot = AsyncMock()
        await update_challenge_applicant_count(bot, "inline_abc", 12345, 3, "testbot")
        bot.edit_message_reply_markup.assert_awaited_once()

    async def test_logs_on_exception(self) -> None:
        bot = AsyncMock()
        bot.edit_message_reply_markup = AsyncMock(side_effect=RuntimeError("API error"))

        with patch("src.modules.bot.notifications.logger") as mock_logger:
            await update_challenge_applicant_count(bot, "inline_abc", 12345, 3, "testbot")

        mock_logger.exception.assert_called_once()
