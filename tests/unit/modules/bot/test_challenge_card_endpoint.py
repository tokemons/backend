from __future__ import annotations

from unittest.mock import AsyncMock, patch

from src.modules.bot.dto import ChallengeCardData
from src.modules.bot.routers.challenge_card import _fetch_sprite, get_challenge_card

_PATCH_SESSION_MAKER = "src.modules.bot.routers.challenge_card.AsyncSessionMaker"
_PATCH_GET_CARD_DATA = "src.modules.bot.routers.challenge_card.get_challenge_card_data"
_PATCH_FETCH_SPRITE = "src.modules.bot.routers.challenge_card._fetch_sprite"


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
        with patch("src.modules.bot.routers.challenge_card.settings") as mock_settings:
            mock_settings.sprites.base_url = ""
            result = await _fetch_sprite("https://nonexistent.invalid/sprite.png")
        assert result is None
