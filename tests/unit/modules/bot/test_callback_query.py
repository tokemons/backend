from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from aiogram import Router

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.modules.bot.handlers.callback_query import (
    _process_accept,
    _process_accept_by_telegram_id,
    register_callback_handlers,
)

_PATCH_RESOLVE_USER = "src.modules.bot.handlers.callback_query.resolve_user_by_telegram_id"
_PATCH_APPLY = "src.modules.bot.handlers.callback_query.apply_to_challenge"
_PATCH_FIND_OR_CREATE = "src.modules.bot.handlers.callback_query.find_or_create_challenge"
_PATCH_SESSION_MAKER = "src.modules.bot.handlers.callback_query.AsyncSessionMaker"


_PATCH_SET_INLINE_MSG_ID = "src.modules.bot.handlers.callback_query.set_inline_message_id"


def _make_callback(telegram_id: int = 12345) -> MagicMock:
    cb = AsyncMock()
    cb.from_user = MagicMock()
    cb.from_user.id = telegram_id
    cb.inline_message_id = None
    cb.bot = None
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


class TestProcessAcceptByTelegramId:
    async def test_self_apply(self) -> None:
        cb = _make_callback(telegram_id=111)
        result = await _process_accept_by_telegram_id(cb, challenger_telegram_id=111)
        assert "own challenge" in result.lower()

    async def test_unregistered_applicant(self) -> None:
        cb = _make_callback(telegram_id=222)
        session = AsyncMock()

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_RESOLVE_USER, return_value=None),
        ):
            result = await _process_accept_by_telegram_id(cb, challenger_telegram_id=111)

        assert "register" in result.lower()

    async def test_unregistered_challenger(self) -> None:
        cb = _make_callback(telegram_id=222)
        session = AsyncMock()
        applicant_user = MagicMock()
        applicant_user.id = uuid.uuid4()

        def resolve_side_effect(_session: MagicMock, tg_id: int) -> MagicMock | None:
            if tg_id == 222:
                return applicant_user
            return None

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_RESOLVE_USER, side_effect=resolve_side_effect),
        ):
            result = await _process_accept_by_telegram_id(cb, challenger_telegram_id=111)

        assert "not registered" in result.lower()

    async def test_happy_path(self) -> None:
        cb = _make_callback(telegram_id=222)
        session = AsyncMock()
        applicant_user = MagicMock()
        applicant_user.id = uuid.uuid4()
        challenger_user = MagicMock()
        challenger_user.id = uuid.uuid4()
        challenge = MagicMock()
        challenge.id = uuid.uuid4()

        def resolve_side_effect(_session: MagicMock, tg_id: int) -> MagicMock:
            return applicant_user if tg_id == 222 else challenger_user

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_RESOLVE_USER, side_effect=resolve_side_effect),
            patch(_PATCH_FIND_OR_CREATE, return_value=challenge),
            patch(_PATCH_APPLY, return_value=MagicMock()),
            patch(_PATCH_SET_INLINE_MSG_ID),
        ):
            result = await _process_accept_by_telegram_id(cb, challenger_telegram_id=111)

        assert "Request sent" in result
        session.commit.assert_awaited_once()
