from __future__ import annotations

from src.modules.bot.constants import BUTTON_EXPIRED_TEXT
from src.modules.bot.keyboards import expired_keyboard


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
