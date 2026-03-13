from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from aiogram import Router

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.modules.bot.handlers.callback_query import _process_accept, register_callback_handlers

_PATCH_RESOLVE_USER = "src.modules.bot.handlers.callback_query.resolve_user_by_telegram_id"
_PATCH_APPLY = "src.modules.bot.handlers.callback_query.apply_to_challenge"
_PATCH_SESSION_MAKER = "src.modules.bot.handlers.callback_query.AsyncSessionMaker"


def _make_callback(telegram_id: int = 12345) -> MagicMock:
    cb = AsyncMock()
    cb.from_user = MagicMock()
    cb.from_user.id = telegram_id
    return cb


def _make_session_ctx(session: AsyncMock) -> AsyncMock:
    ctx = AsyncMock()
    ctx.__aenter__ = AsyncMock(return_value=session)
    ctx.__aexit__ = AsyncMock(return_value=False)
    return ctx


class TestRegisterCallbackHandlers:
    def test_registers_handlers(self) -> None:
        router = Router(name="test")
        register_callback_handlers(router)
        assert len(router.callback_query.handlers) >= 1


class TestProcessAccept:
    async def test_unregistered_user(self) -> None:
        cb = _make_callback()
        session = AsyncMock()

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_RESOLVE_USER, return_value=None),
        ):
            result = await _process_accept(cb, uuid.uuid4())

        assert "register" in result.lower()

    async def test_happy_path(self) -> None:
        cb = _make_callback()
        session = AsyncMock()
        user = MagicMock()
        user.id = uuid.uuid4()

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_RESOLVE_USER, return_value=user),
            patch(_PATCH_APPLY, return_value=MagicMock()),
        ):
            result = await _process_accept(cb, uuid.uuid4())

        assert "Request sent" in result
        session.commit.assert_awaited_once()

    async def test_conflict_error(self) -> None:
        cb = _make_callback()
        session = AsyncMock()
        user = MagicMock()
        user.id = uuid.uuid4()

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_RESOLVE_USER, return_value=user),
            patch(_PATCH_APPLY, side_effect=ConflictError("Already applied")),
        ):
            result = await _process_accept(cb, uuid.uuid4())

        assert "Already applied" in result

    async def test_not_found_error(self) -> None:
        cb = _make_callback()
        session = AsyncMock()
        user = MagicMock()
        user.id = uuid.uuid4()

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_RESOLVE_USER, return_value=user),
            patch(_PATCH_APPLY, side_effect=NotFoundError("Not found")),
        ):
            result = await _process_accept(cb, uuid.uuid4())

        assert "expired" in result.lower()

    async def test_validation_error(self) -> None:
        cb = _make_callback()
        session = AsyncMock()
        user = MagicMock()
        user.id = uuid.uuid4()

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_RESOLVE_USER, return_value=user),
            patch(_PATCH_APPLY, side_effect=ValidationError("Cannot apply to your own challenge")),
        ):
            result = await _process_accept(cb, uuid.uuid4())

        assert "Cannot apply" in result
