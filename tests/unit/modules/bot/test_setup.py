from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from src.modules.bot.setup import create_bot, create_dispatcher, on_shutdown, on_startup

_PATCH_SETTINGS = "src.modules.bot.setup.settings"


class TestCreateBot:
    def test_returns_bot_when_token_configured(self) -> None:
        mock_settings = MagicMock()
        mock_settings.telegram.bot_token.get_secret_value.return_value = "123:ABC"

        with patch(_PATCH_SETTINGS, mock_settings):
            bot = create_bot()

        assert bot is not None

    def test_returns_none_when_token_empty(self) -> None:
        mock_settings = MagicMock()
        mock_settings.telegram.bot_token.get_secret_value.return_value = ""

        with patch(_PATCH_SETTINGS, mock_settings):
            bot = create_bot()

        assert bot is None


class TestCreateDispatcher:
    def test_returns_dispatcher_with_routers(self) -> None:
        dp = create_dispatcher()
        assert dp is not None
        # The dispatcher should have included routers
        assert len(dp.sub_routers) >= 2


class TestOnStartup:
    async def test_sets_webhook_when_url_configured(self) -> None:
        mock_settings = MagicMock()
        mock_settings.telegram.webhook_url = "https://example.com/bot/webhook"
        mock_settings.telegram.webhook_secret.get_secret_value.return_value = "secret123"

        bot = AsyncMock()

        with patch(_PATCH_SETTINGS, mock_settings):
            await on_startup(bot)

        bot.set_webhook.assert_awaited_once_with(
            url="https://example.com/bot/webhook",
            secret_token="secret123",
            drop_pending_updates=True,
        )

    async def test_skips_when_no_webhook_url(self) -> None:
        mock_settings = MagicMock()
        mock_settings.telegram.webhook_url = ""

        bot = AsyncMock()

        with patch(_PATCH_SETTINGS, mock_settings):
            await on_startup(bot)

        bot.set_webhook.assert_not_awaited()

    async def test_empty_secret_passes_none(self) -> None:
        mock_settings = MagicMock()
        mock_settings.telegram.webhook_url = "https://example.com/bot/webhook"
        mock_settings.telegram.webhook_secret.get_secret_value.return_value = ""

        bot = AsyncMock()

        with patch(_PATCH_SETTINGS, mock_settings):
            await on_startup(bot)

        bot.set_webhook.assert_awaited_once_with(
            url="https://example.com/bot/webhook",
            secret_token=None,
            drop_pending_updates=True,
        )


class TestOnShutdown:
    async def test_closes_bot_session(self) -> None:
        bot = AsyncMock()
        bot.session = AsyncMock()

        await on_shutdown(bot)

        bot.session.close.assert_awaited_once()

    async def test_logs_on_close_error(self) -> None:
        bot = AsyncMock()
        bot.session = AsyncMock()
        bot.session.close = AsyncMock(side_effect=RuntimeError("close failed"))

        with patch("src.modules.bot.setup.logger") as mock_logger:
            await on_shutdown(bot)

        mock_logger.exception.assert_called_once()
