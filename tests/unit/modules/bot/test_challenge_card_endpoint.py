from __future__ import annotations

from unittest.mock import AsyncMock, patch

from src.modules.bot.dto import ChallengeCardData
from src.modules.bot.routers.challenge_card import _fetch_sprite, get_challenge_card

_PATCH_SESSION_MAKER = "src.modules.bot.routers.challenge_card.AsyncSessionMaker"
_PATCH_GET_CARD_DATA = "src.modules.bot.routers.challenge_card.get_challenge_card_data"
_PATCH_FETCH_SPRITE = "src.modules.bot.routers.challenge_card._fetch_sprite"
_PATCH_SETTINGS = "src.modules.bot.routers.challenge_card.settings"


def _make_session_ctx(session: AsyncMock) -> AsyncMock:
    ctx = AsyncMock()
    ctx.__aenter__ = AsyncMock(return_value=session)
    ctx.__aexit__ = AsyncMock(return_value=False)
    return ctx


class TestGetChallengeCardEndpoint:
    async def test_returns_png(self) -> None:
        session = AsyncMock()
        card_data = ChallengeCardData(
            display_name="Ash",
            creature_level=42,
            species_name="Pikachu",
            species_slug="pikachu",
            sprite_url=None,
            is_shiny=False,
        )

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_GET_CARD_DATA, return_value=card_data),
        ):
            response = await get_challenge_card(telegram_id=123)

        assert response.media_type == "image/png"
        assert response.headers["cache-control"] == "public, max-age=300"
        assert response.body[:8] == b"\x89PNG\r\n\x1a\n"

    async def test_fallback_when_user_not_found(self) -> None:
        session = AsyncMock()

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_GET_CARD_DATA, return_value=None),
        ):
            response = await get_challenge_card(telegram_id=999)

        assert response.media_type == "image/png"
        assert response.body[:8] == b"\x89PNG\r\n\x1a\n"


class TestFetchSprite:
    async def test_returns_none_on_failure(self) -> None:
        with patch(_PATCH_SETTINGS) as mock_settings:
            mock_settings.sprites.base_url = ""
            result = await _fetch_sprite("https://nonexistent.invalid/sprite.png")
        assert result is None

    async def test_returns_bytes_on_success(self) -> None:
        """Successful sprite fetch returns response content bytes."""
        mock_response = AsyncMock()
        mock_response.content = b"PNG_SPRITE_DATA"
        mock_response.raise_for_status = lambda: None

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response

        with (
            patch(_PATCH_SETTINGS) as mock_settings,
            patch("src.modules.bot.routers.challenge_card.httpx.AsyncClient") as mock_client_cls,
        ):
            mock_settings.sprites.base_url = "https://sprites.example.com"
            mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await _fetch_sprite("pikachu.png")

        assert result == b"PNG_SPRITE_DATA"
        mock_client.get.assert_awaited_once_with("https://sprites.example.com/pikachu.png")

    async def test_raise_for_status_returns_none_on_http_error(self) -> None:
        """When raise_for_status raises, _fetch_sprite returns None."""
        from unittest.mock import MagicMock

        import httpx

        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Not Found",
            request=httpx.Request("GET", "https://example.com"),
            response=httpx.Response(404),
        )

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response

        with (
            patch(_PATCH_SETTINGS) as mock_settings,
            patch("src.modules.bot.routers.challenge_card.httpx.AsyncClient") as mock_client_cls,
        ):
            mock_settings.sprites.base_url = "https://sprites.example.com"
            mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await _fetch_sprite("missing.png")

        assert result is None

    async def test_absolute_url_used_directly(self) -> None:
        """When sprite_url starts with http, base_url is not prepended."""
        mock_response = AsyncMock()
        mock_response.content = b"SPRITE"
        mock_response.raise_for_status = lambda: None

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response

        with (
            patch(_PATCH_SETTINGS) as mock_settings,
            patch("src.modules.bot.routers.challenge_card.httpx.AsyncClient") as mock_client_cls,
        ):
            mock_settings.sprites.base_url = "https://sprites.example.com"
            mock_client_cls.return_value.__aenter__ = AsyncMock(return_value=mock_client)
            mock_client_cls.return_value.__aexit__ = AsyncMock(return_value=False)

            result = await _fetch_sprite("https://other.cdn.com/pikachu.png")

        assert result == b"SPRITE"
        mock_client.get.assert_awaited_once_with("https://other.cdn.com/pikachu.png")

    async def test_with_sprite_url_in_card_endpoint(self) -> None:
        """End-to-end: card endpoint fetches sprite when sprite_url is set."""
        session = AsyncMock()
        card_data = ChallengeCardData(
            display_name="Ash",
            creature_level=42,
            species_name="Pikachu",
            species_slug="pikachu",
            sprite_url="pikachu.png",
            is_shiny=False,
        )

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_GET_CARD_DATA, return_value=card_data),
            patch(_PATCH_FETCH_SPRITE, return_value=None) as mock_fetch,
        ):
            response = await get_challenge_card(telegram_id=123)

        mock_fetch.assert_awaited_once_with("pikachu.png")
        assert response.media_type == "image/png"
