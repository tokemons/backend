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
_PATCH_SETTINGS = "src.modules.bot.handlers.callback_query.settings"
_PATCH_APPLICANT_REPO = "src.modules.bot.handlers.callback_query.BattleChallengeApplicantRepository"
_PATCH_UPDATE_COUNT = "src.modules.bot.handlers.callback_query.update_challenge_applicant_count"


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

    async def test_find_or_create_validation_error(self) -> None:
        """ValidationError from find_or_create_challenge returns error detail."""
        cb = _make_callback(telegram_id=222)
        session = AsyncMock()
        applicant_user = MagicMock()
        applicant_user.id = uuid.uuid4()
        challenger_user = MagicMock()
        challenger_user.id = uuid.uuid4()

        def resolve_side_effect(_session: MagicMock, tg_id: int) -> MagicMock:
            return applicant_user if tg_id == 222 else challenger_user

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_RESOLVE_USER, side_effect=resolve_side_effect),
            patch(_PATCH_FIND_OR_CREATE, side_effect=ValidationError("Not battle ready")),
        ):
            result = await _process_accept_by_telegram_id(cb, challenger_telegram_id=111)

        assert "Not battle ready" in result

    async def test_find_or_create_generic_exception(self) -> None:
        """Generic exception from find_or_create_challenge returns generic message."""
        cb = _make_callback(telegram_id=222)
        session = AsyncMock()
        applicant_user = MagicMock()
        applicant_user.id = uuid.uuid4()
        challenger_user = MagicMock()
        challenger_user.id = uuid.uuid4()

        def resolve_side_effect(_session: MagicMock, tg_id: int) -> MagicMock:
            return applicant_user if tg_id == 222 else challenger_user

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_RESOLVE_USER, side_effect=resolve_side_effect),
            patch(_PATCH_FIND_OR_CREATE, side_effect=RuntimeError("DB down")),
        ):
            result = await _process_accept_by_telegram_id(cb, challenger_telegram_id=111)

        assert "Something went wrong" in result

    async def test_set_inline_message_id_called(self) -> None:
        """set_inline_message_id is called when inline_message_id is present."""
        cb = _make_callback(telegram_id=222)
        cb.inline_message_id = "inline-msg-123"
        cb.bot = MagicMock()
        session = AsyncMock()
        applicant_user = MagicMock()
        applicant_user.id = uuid.uuid4()
        challenger_user = MagicMock()
        challenger_user.id = uuid.uuid4()
        challenge = MagicMock()
        challenge.id = uuid.uuid4()

        def resolve_side_effect(_session: MagicMock, tg_id: int) -> MagicMock:
            return applicant_user if tg_id == 222 else challenger_user

        mock_applicant_repo = AsyncMock()
        mock_applicant_repo.count_pending_applicants.return_value = 3

        session_ctx = _make_session_ctx(session)
        call_count = 0

        def session_maker_factory() -> AsyncMock:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return session_ctx
            return _make_session_ctx(AsyncMock())

        with (
            patch(_PATCH_SESSION_MAKER, side_effect=session_maker_factory),
            patch(_PATCH_RESOLVE_USER, side_effect=resolve_side_effect),
            patch(_PATCH_FIND_OR_CREATE, return_value=challenge),
            patch(_PATCH_APPLY, return_value=MagicMock()),
            patch(_PATCH_SET_INLINE_MSG_ID) as mock_set_inline,
            patch(_PATCH_APPLICANT_REPO, return_value=mock_applicant_repo),
            patch(_PATCH_UPDATE_COUNT) as mock_update_count,
            patch(_PATCH_SETTINGS) as mock_settings,
        ):
            mock_settings.telegram.bot_username = "testbot"
            result = await _process_accept_by_telegram_id(cb, challenger_telegram_id=111)

        assert "Request sent" in result
        mock_set_inline.assert_awaited_once_with(session, challenge.id, "inline-msg-123")
        mock_update_count.assert_awaited_once()

    async def test_generic_apply_exception(self) -> None:
        """Generic exception during apply_to_challenge returns generic message."""
        cb = _make_callback()
        session = AsyncMock()
        user = MagicMock()
        user.id = uuid.uuid4()

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_RESOLVE_USER, return_value=user),
            patch(_PATCH_APPLY, side_effect=RuntimeError("Unexpected")),
        ):
            result = await _process_accept(cb, uuid.uuid4())

        assert "Something went wrong" in result


class TestHandleAcceptBattleCallback:
    async def test_callback_data_none_early_return(self) -> None:
        """When callback.data is None, handler returns early without error."""
        router = Router(name="test")
        register_callback_handlers(router)

        cb = AsyncMock()
        cb.data = None
        cb.from_user = MagicMock()
        cb.from_user.id = 12345

        handler_fn = router.callback_query.handlers[0].callback
        await handler_fn(cb)

        cb.answer.assert_not_awaited()

    async def test_lazy_flow_routing(self) -> None:
        """accept_battle:tg:<id> triggers the telegram ID flow."""
        router = Router(name="test")
        register_callback_handlers(router)

        cb = AsyncMock()
        cb.data = "accept_battle:tg:99999"
        cb.from_user = MagicMock()
        cb.from_user.id = 12345
        cb.inline_message_id = None
        cb.bot = None

        session = AsyncMock()

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_RESOLVE_USER, return_value=None),
        ):
            handler_fn = router.callback_query.handlers[0].callback
            await handler_fn(cb)

        cb.answer.assert_awaited_once()
        answer_text = cb.answer.call_args[0][0]
        assert "register" in answer_text.lower()

    async def test_direct_flow_routing(self) -> None:
        """accept_battle:<uuid> triggers the direct challenge ID flow."""
        router = Router(name="test")
        register_callback_handlers(router)

        challenge_id = uuid.uuid4()
        cb = AsyncMock()
        cb.data = f"accept_battle:{challenge_id}"
        cb.from_user = MagicMock()
        cb.from_user.id = 12345

        session = AsyncMock()

        with (
            patch(_PATCH_SESSION_MAKER, return_value=_make_session_ctx(session)),
            patch(_PATCH_RESOLVE_USER, return_value=None),
        ):
            handler_fn = router.callback_query.handlers[0].callback
            await handler_fn(cb)

        cb.answer.assert_awaited_once()
        answer_text = cb.answer.call_args[0][0]
        assert "register" in answer_text.lower()

    async def test_invalid_tg_id_answers_invalid_challenge(self) -> None:
        """accept_battle:tg:not_a_number answers 'Invalid challenge'."""
        router = Router(name="test")
        register_callback_handlers(router)

        cb = AsyncMock()
        cb.data = "accept_battle:tg:not_a_number"
        cb.from_user = MagicMock()
        cb.from_user.id = 12345

        handler_fn = router.callback_query.handlers[0].callback
        await handler_fn(cb)

        cb.answer.assert_awaited_once_with("Invalid challenge", show_alert=True)

    async def test_invalid_uuid_answers_invalid_challenge(self) -> None:
        """accept_battle:not-a-uuid answers 'Invalid challenge'."""
        router = Router(name="test")
        register_callback_handlers(router)

        cb = AsyncMock()
        cb.data = "accept_battle:not-a-uuid"
        cb.from_user = MagicMock()
        cb.from_user.id = 12345

        handler_fn = router.callback_query.handlers[0].callback
        await handler_fn(cb)

        cb.answer.assert_awaited_once_with("Invalid challenge", show_alert=True)
