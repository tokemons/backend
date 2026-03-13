from __future__ import annotations

from aiogram import Router

from src.modules.bot.handlers.inline_query import register_inline_handlers


class TestRegisterInlineHandlers:
    def test_registers_handlers(self) -> None:
        router = Router(name="test")
        register_inline_handlers(router)
        assert len(router.inline_query.handlers) >= 1
