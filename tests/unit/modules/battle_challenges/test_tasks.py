from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from src.modules.battle_challenges.tasks import _expire_challenges

_PATCH_SESSION_MAKER = "src.modules.battle_challenges.tasks.AsyncSessionMaker"
_PATCH_REPO = "src.modules.battle_challenges.tasks.BattleChallengeRepository"
_PATCH_NOTIFY = "src.modules.battle_challenges.tasks.update_challenge_to_expired"
_PATCH_SETTINGS = "src.modules.battle_challenges.tasks.settings"


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def mock_session_maker(mock_session: AsyncMock) -> AsyncMock:
    ctx = AsyncMock()
    ctx.__aenter__.return_value = mock_session
    ctx.__aexit__.return_value = None
    return ctx


class TestExpireChallenges:
    async def test_no_expired_no_telegram_calls(self, mock_session_maker: AsyncMock, mock_session: AsyncMock) -> None:
        repo = AsyncMock()
        repo.expire_stale.return_value = (0, [])

        with (
            patch(_PATCH_SESSION_MAKER, return_value=mock_session_maker),
            patch(_PATCH_REPO, return_value=repo),
            patch(_PATCH_NOTIFY) as mock_notify,
        ):
            await _expire_challenges(bot=None)

        mock_notify.assert_not_awaited()
        mock_session.commit.assert_awaited_once()

    async def test_expired_with_inline_ids_sends_notifications(
        self,
        mock_session_maker: AsyncMock,
    ) -> None:
        repo = AsyncMock()
        repo.expire_stale.return_value = (2, ["msg_1", "msg_2"])

        bot = AsyncMock()
        mock_settings = AsyncMock()
        mock_settings.telegram.bot_username = "testbot"

        with (
            patch(_PATCH_SESSION_MAKER, return_value=mock_session_maker),
            patch(_PATCH_REPO, return_value=repo),
            patch(_PATCH_NOTIFY) as mock_notify,
            patch(_PATCH_SETTINGS, mock_settings),
        ):
            await _expire_challenges(bot=bot)

        assert mock_notify.await_count == 2
        mock_notify.assert_any_await(bot, "msg_1", "testbot")
        mock_notify.assert_any_await(bot, "msg_2", "testbot")

    async def test_no_bot_skips_notifications(
        self,
        mock_session_maker: AsyncMock,
    ) -> None:
        repo = AsyncMock()
        repo.expire_stale.return_value = (1, ["msg_1"])

        with (
            patch(_PATCH_SESSION_MAKER, return_value=mock_session_maker),
            patch(_PATCH_REPO, return_value=repo),
            patch(_PATCH_NOTIFY) as mock_notify,
        ):
            await _expire_challenges(bot=None)

        mock_notify.assert_not_awaited()

    async def test_expired_without_inline_ids_no_notifications(
        self,
        mock_session_maker: AsyncMock,
    ) -> None:
        repo = AsyncMock()
        repo.expire_stale.return_value = (3, [])

        bot = AsyncMock()

        with (
            patch(_PATCH_SESSION_MAKER, return_value=mock_session_maker),
            patch(_PATCH_REPO, return_value=repo),
            patch(_PATCH_NOTIFY) as mock_notify,
        ):
            await _expire_challenges(bot=bot)

        mock_notify.assert_not_awaited()
