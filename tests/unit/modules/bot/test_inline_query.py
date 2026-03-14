from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from aiogram import Router
from aiogram.types import InlineQueryResultArticle, InlineQueryResultPhoto

from src.modules.bot.dto import ChallengeCardData
from src.modules.bot.handlers.inline_query import (
    _build_article_fallback,
    _build_photo_result,
    register_inline_handlers,
)

_PATCH_SETTINGS = "src.modules.bot.handlers.inline_query.settings"
_PATCH_LOAD_CARD_DATA = "src.modules.bot.handlers.inline_query._load_card_data"
_PATCH_SESSION_MAKER = "src.modules.bot.handlers.inline_query.AsyncSessionMaker"
_PATCH_GET_CARD_DATA = "src.modules.bot.handlers.inline_query.get_challenge_card_data"


class TestRegisterInlineHandlers:
    def test_registers_handlers(self) -> None:
        router = Router(name="test")
        register_inline_handlers(router)
        assert len(router.inline_query.handlers) >= 1


class TestBuildPhotoResult:
    def test_returns_photo_result(self) -> None:
        data = ChallengeCardData(
            display_name="Ash",
            creature_level=42,
            species_name="Pikachu",
            species_slug="pikachu",
            sprite_url="https://example.com/sprite.png",
            is_shiny=False,
        )
        result = _build_photo_result(data, 123, "testbot", "https://api.test.io")

        assert isinstance(result, InlineQueryResultPhoto)
        assert result.photo_url == "https://api.test.io/bot/challenge-card/123"
        assert result.photo_width == 600
        assert result.photo_height == 320
        assert "Ash" in (result.caption or "")
        assert "Pikachu" in (result.caption or "")
        assert result.parse_mode == "HTML"

    def test_caption_contains_level(self) -> None:
        data = ChallengeCardData(
            display_name="Misty",
            creature_level=10,
            species_name="Starmie",
            species_slug="starmie",
            sprite_url=None,
            is_shiny=True,
        )
        result = _build_photo_result(data, 456, "testbot", "https://api.test.io")
        assert "Lv.10" in (result.caption or "")

    def test_keyboard_has_two_rows(self) -> None:
        data = ChallengeCardData(
            display_name="Brock",
            creature_level=15,
            species_name="Onix",
            species_slug="onix",
            sprite_url=None,
            is_shiny=False,
        )
        result = _build_photo_result(data, 789, "testbot", "https://api.test.io")
        assert result.reply_markup is not None
        assert len(result.reply_markup.inline_keyboard) == 2


class TestBuildArticleFallback:
    def test_returns_article_result(self) -> None:
        result = _build_article_fallback(123, "testbot")
        assert isinstance(result, InlineQueryResultArticle)
        assert result.title == "Battle Request"

    def test_reply_markup_present(self) -> None:
        result = _build_article_fallback(123, "testbot")
        assert result.reply_markup is not None


class TestHandleInlineQuery:
    async def test_non_battle_query_returns_empty(self) -> None:
        router = Router(name="test")
        register_inline_handlers(router)

        query = AsyncMock()
        query.query = "something_else"
        query.from_user = MagicMock()
        query.from_user.id = 123
        query.answer = AsyncMock()

        handler_fn = router.inline_query.handlers[0].callback
        await handler_fn(query)

        query.answer.assert_awaited_once()
        args = query.answer.call_args
        assert args[0][0] == []

    async def test_battle_query_with_card_data(self) -> None:
        router = Router(name="test")
        register_inline_handlers(router)

        query = AsyncMock()
        query.query = "battle"
        query.from_user = MagicMock()
        query.from_user.id = 123
        query.answer = AsyncMock()

        card_data = ChallengeCardData(
            display_name="Ash",
            creature_level=42,
            species_name="Pikachu",
            species_slug="pikachu",
            sprite_url=None,
            is_shiny=False,
        )

        mock_settings = MagicMock()
        mock_settings.telegram.bot_username = "testbot"
        mock_settings.telegram.public_base_url = "https://api.test.io"
        mock_settings.telegram.challenge_preview_image_url = ""

        with (
            patch(_PATCH_SETTINGS, mock_settings),
            patch(_PATCH_LOAD_CARD_DATA, return_value=card_data),
        ):
            handler_fn = router.inline_query.handlers[0].callback
            await handler_fn(query)

        query.answer.assert_awaited_once()
        results = query.answer.call_args[0][0]
        assert len(results) == 1
        assert isinstance(results[0], InlineQueryResultPhoto)

    async def test_battle_query_fallback_no_public_url(self) -> None:
        router = Router(name="test")
        register_inline_handlers(router)

        query = AsyncMock()
        query.query = ""
        query.from_user = MagicMock()
        query.from_user.id = 123
        query.answer = AsyncMock()

        mock_settings = MagicMock()
        mock_settings.telegram.bot_username = "testbot"
        mock_settings.telegram.public_base_url = ""
        mock_settings.telegram.challenge_preview_image_url = ""

        with (
            patch(_PATCH_SETTINGS, mock_settings),
            patch(_PATCH_LOAD_CARD_DATA, return_value=None),
        ):
            handler_fn = router.inline_query.handlers[0].callback
            await handler_fn(query)

        query.answer.assert_awaited_once()
        results = query.answer.call_args[0][0]
        assert len(results) == 1
        assert isinstance(results[0], InlineQueryResultArticle)


class TestLoadCardData:
    async def test_calls_get_challenge_card_data(self) -> None:
        """_load_card_data delegates to get_challenge_card_data service."""
        from src.modules.bot.handlers.inline_query import _load_card_data

        session = AsyncMock()
        session_ctx = AsyncMock()
        session_ctx.__aenter__ = AsyncMock(return_value=session)
        session_ctx.__aexit__ = AsyncMock(return_value=False)

        expected = ChallengeCardData(
            display_name="Ash",
            creature_level=42,
            species_name="Pikachu",
            species_slug="pikachu",
            sprite_url=None,
            is_shiny=False,
        )

        with (
            patch(_PATCH_SESSION_MAKER, return_value=session_ctx),
            patch(_PATCH_GET_CARD_DATA, return_value=expected) as mock_get,
        ):
            result = await _load_card_data(telegram_id=123)

        mock_get.assert_awaited_once_with(session, 123)
        assert result == expected

    async def test_returns_none_when_no_data(self) -> None:
        """_load_card_data returns None when service returns None."""
        from src.modules.bot.handlers.inline_query import _load_card_data

        session = AsyncMock()
        session_ctx = AsyncMock()
        session_ctx.__aenter__ = AsyncMock(return_value=session)
        session_ctx.__aexit__ = AsyncMock(return_value=False)

        with (
            patch(_PATCH_SESSION_MAKER, return_value=session_ctx),
            patch(_PATCH_GET_CARD_DATA, return_value=None),
        ):
            result = await _load_card_data(telegram_id=999)

        assert result is None
