from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from src.modules.bot.dto import ChallengeCardData
from src.modules.bot.services import get_challenge_card_data

_PATCH_SESSION_EXECUTE = "sqlalchemy.ext.asyncio.AsyncSession.execute"


class TestGetChallengeCardData:
    async def test_returns_none_when_no_data(self) -> None:
        session = AsyncMock()
        result_mock = MagicMock()
        result_mock.one_or_none.return_value = None
        session.execute = AsyncMock(return_value=result_mock)

        result = await get_challenge_card_data(session, telegram_id=12345)
        assert result is None

    async def test_returns_card_data(self) -> None:
        session = AsyncMock()
        row = MagicMock()
        row.tuple.return_value = (
            "Ash",
            42,
            False,
            "Pikachu",
            "pikachu",
            "sprites/pikachu.png",
            "sprites/pikachu_shiny.png",
        )
        result_mock = MagicMock()
        result_mock.one_or_none.return_value = row
        session.execute = AsyncMock(return_value=result_mock)

        result = await get_challenge_card_data(session, telegram_id=12345)

        assert result is not None
        assert isinstance(result, ChallengeCardData)
        assert result.display_name == "Ash"
        assert result.creature_level == 42
        assert result.species_name == "Pikachu"
        assert result.species_slug == "pikachu"
        assert result.sprite_url == "sprites/pikachu.png"
        assert result.is_shiny is False

    async def test_shiny_uses_shiny_sprite(self) -> None:
        session = AsyncMock()
        row = MagicMock()
        row.tuple.return_value = (
            "Red",
            100,
            True,
            "Charizard",
            "charizard",
            "sprites/charizard.png",
            "sprites/charizard_shiny.png",
        )
        result_mock = MagicMock()
        result_mock.one_or_none.return_value = row
        session.execute = AsyncMock(return_value=result_mock)

        result = await get_challenge_card_data(session, telegram_id=67890)

        assert result is not None
        assert result.sprite_url == "sprites/charizard_shiny.png"
        assert result.is_shiny is True

    async def test_no_display_name_defaults_to_trainer(self) -> None:
        session = AsyncMock()
        row = MagicMock()
        row.tuple.return_value = (None, 5, False, "Bulbasaur", "bulbasaur", "sprites/bulbasaur.png", None)
        result_mock = MagicMock()
        result_mock.one_or_none.return_value = row
        session.execute = AsyncMock(return_value=result_mock)

        result = await get_challenge_card_data(session, telegram_id=11111)

        assert result is not None
        assert result.display_name == "Trainer"
