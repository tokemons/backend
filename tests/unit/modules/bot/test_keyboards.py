from __future__ import annotations

import uuid

from src.modules.bot.constants import (
    BUTTON_COMPLETED_TEXT,
    BUTTON_EXPIRED_TEXT,
    BUTTON_OPEN_GAME_TEXT,
    BUTTON_REQUEST_TEXT,
)
from src.modules.bot.keyboards import (
    accept_battle_keyboard,
    accept_battle_keyboard_by_telegram_id,
    challenge_keyboard,
    completed_keyboard,
    expired_keyboard,
)


class TestExpiredKeyboard:
    def test_button_text(self) -> None:
        kb = expired_keyboard("testbot")
        button = kb.inline_keyboard[0][0]
        assert button.text == BUTTON_EXPIRED_TEXT

    def test_button_url(self) -> None:
        kb = expired_keyboard("testbot")
        button = kb.inline_keyboard[0][0]
        assert button.url == "https://t.me/testbot/game"

    def test_single_row_single_button(self) -> None:
        kb = expired_keyboard("testbot")
        assert len(kb.inline_keyboard) == 1
        assert len(kb.inline_keyboard[0]) == 1


class TestCompletedKeyboard:
    def test_button_text(self) -> None:
        kb = completed_keyboard("testbot")
        button = kb.inline_keyboard[0][0]
        assert button.text == BUTTON_COMPLETED_TEXT


class TestChallengeKeyboard:
    def test_two_rows(self) -> None:
        kb = challenge_keyboard(123, "testbot")
        assert len(kb.inline_keyboard) == 2

    def test_request_button_text(self) -> None:
        kb = challenge_keyboard(123, "testbot")
        button = kb.inline_keyboard[0][0]
        assert button.text == BUTTON_REQUEST_TEXT

    def test_request_button_with_count(self) -> None:
        kb = challenge_keyboard(123, "testbot", count=3)
        button = kb.inline_keyboard[0][0]
        assert "[3]" in button.text
        assert BUTTON_REQUEST_TEXT in button.text

    def test_open_game_button(self) -> None:
        kb = challenge_keyboard(123, "testbot")
        button = kb.inline_keyboard[1][0]
        assert button.text == BUTTON_OPEN_GAME_TEXT
        assert button.url == "https://t.me/testbot/game"

    def test_callback_data(self) -> None:
        kb = challenge_keyboard(123, "testbot")
        button = kb.inline_keyboard[0][0]
        assert button.callback_data == "accept_battle:tg:123"


class TestAcceptBattleKeyboard:
    def test_button_uses_request_text(self) -> None:
        challenge_id = uuid.uuid4()
        kb = accept_battle_keyboard(challenge_id)
        button = kb.inline_keyboard[0][0]
        assert button.text == BUTTON_REQUEST_TEXT
        assert button.callback_data == f"accept_battle:{challenge_id}"


class TestAcceptBattleKeyboardByTelegramId:
    def test_delegates_to_challenge_keyboard(self) -> None:
        kb = accept_battle_keyboard_by_telegram_id(123, "testbot")
        assert len(kb.inline_keyboard) == 2

    def test_with_count(self) -> None:
        kb = accept_battle_keyboard_by_telegram_id(123, "testbot", count=5)
        button = kb.inline_keyboard[0][0]
        assert "[5]" in button.text
