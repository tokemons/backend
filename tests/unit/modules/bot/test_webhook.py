from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import status

from src.modules.bot.webhook import telegram_webhook

_PATCH_SETTINGS = "src.modules.bot.webhook.settings"
_PATCH_GET_BOT = "src.modules.bot.webhook.get_bot"
_PATCH_GET_DISPATCHER = "src.modules.bot.webhook.get_dispatcher"


def _make_request(
    *,
    secret_header: str | None = None,
    body: dict[str, object] | None = None,
) -> AsyncMock:
    request = AsyncMock()
    headers: dict[str, str] = {}
    if secret_header is not None:
        headers["X-Telegram-Bot-Api-Secret-Token"] = secret_header
    request.headers = headers
    request.json = AsyncMock(return_value=body or {"update_id": 1})
    app = MagicMock()
    request.app = app
    return request


def _make_settings(webhook_secret: str = "my-secret") -> MagicMock:  # noqa: S107
    mock_settings = MagicMock()
    mock_settings.telegram.webhook_secret.get_secret_value.return_value = webhook_secret
    return mock_settings


class TestTelegramWebhookSecretVerification:
    async def test_wrong_secret_returns_403(self) -> None:
        request = _make_request(secret_header="wrong-secret")
        mock_settings = _make_settings("correct-secret")

        with patch(_PATCH_SETTINGS, mock_settings):
            response = await telegram_webhook(request)

        assert response.status_code == status.HTTP_403_FORBIDDEN

    async def test_missing_secret_header_returns_403(self) -> None:
        request = _make_request()
        mock_settings = _make_settings("correct-secret")

        with patch(_PATCH_SETTINGS, mock_settings):
            response = await telegram_webhook(request)

        assert response.status_code == status.HTTP_403_FORBIDDEN

    async def test_correct_secret_proceeds(self) -> None:
        request = _make_request(secret_header="correct-secret")
        mock_settings = _make_settings("correct-secret")
        bot = MagicMock()
        dp = AsyncMock()

        with (
            patch(_PATCH_SETTINGS, mock_settings),
            patch(_PATCH_GET_BOT, return_value=bot),
            patch(_PATCH_GET_DISPATCHER, return_value=dp),
            patch("src.modules.bot.webhook.Update") as mock_update_cls,
        ):
            mock_update_cls.model_validate.return_value = MagicMock()
            response = await telegram_webhook(request)

        assert response.status_code == status.HTTP_200_OK
        dp.feed_update.assert_awaited_once()

    async def test_empty_secret_skips_verification(self) -> None:
        request = _make_request()
        mock_settings = _make_settings("")
        bot = MagicMock()
        dp = AsyncMock()

        with (
            patch(_PATCH_SETTINGS, mock_settings),
            patch(_PATCH_GET_BOT, return_value=bot),
            patch(_PATCH_GET_DISPATCHER, return_value=dp),
            patch("src.modules.bot.webhook.Update") as mock_update_cls,
        ):
            mock_update_cls.model_validate.return_value = MagicMock()
            response = await telegram_webhook(request)

        assert response.status_code == status.HTTP_200_OK


class TestTelegramWebhookBotNotConfigured:
    async def test_bot_none_returns_200(self) -> None:
        request = _make_request(secret_header="secret")
        mock_settings = _make_settings("secret")

        with (
            patch(_PATCH_SETTINGS, mock_settings),
            patch(_PATCH_GET_BOT, return_value=None),
            patch(_PATCH_GET_DISPATCHER, return_value=MagicMock()),
        ):
            response = await telegram_webhook(request)

        assert response.status_code == status.HTTP_200_OK

    async def test_dispatcher_none_returns_200(self) -> None:
        request = _make_request(secret_header="secret")
        mock_settings = _make_settings("secret")

        with (
            patch(_PATCH_SETTINGS, mock_settings),
            patch(_PATCH_GET_BOT, return_value=MagicMock()),
            patch(_PATCH_GET_DISPATCHER, return_value=None),
        ):
            response = await telegram_webhook(request)

        assert response.status_code == status.HTTP_200_OK


class TestTelegramWebhookErrorHandling:
    async def test_json_parse_error_logs_and_returns_200(self) -> None:
        request = _make_request(secret_header="secret")
        request.json = AsyncMock(side_effect=ValueError("bad json"))
        mock_settings = _make_settings("secret")
        bot = MagicMock()
        dp = AsyncMock()

        with (
            patch(_PATCH_SETTINGS, mock_settings),
            patch(_PATCH_GET_BOT, return_value=bot),
            patch(_PATCH_GET_DISPATCHER, return_value=dp),
            patch("src.modules.bot.webhook.logger") as mock_logger,
        ):
            response = await telegram_webhook(request)

        assert response.status_code == status.HTTP_200_OK
        mock_logger.exception.assert_called_once()

    async def test_feed_update_error_logs_and_returns_200(self) -> None:
        request = _make_request(secret_header="secret")
        mock_settings = _make_settings("secret")
        bot = MagicMock()
        dp = AsyncMock()
        dp.feed_update = AsyncMock(side_effect=RuntimeError("dispatch failed"))

        with (
            patch(_PATCH_SETTINGS, mock_settings),
            patch(_PATCH_GET_BOT, return_value=bot),
            patch(_PATCH_GET_DISPATCHER, return_value=dp),
            patch("src.modules.bot.webhook.Update") as mock_update_cls,
            patch("src.modules.bot.webhook.logger") as mock_logger,
        ):
            mock_update_cls.model_validate.return_value = MagicMock()
            response = await telegram_webhook(request)

        assert response.status_code == status.HTTP_200_OK
        mock_logger.exception.assert_called_once()
