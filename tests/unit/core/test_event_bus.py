from dataclasses import FrozenInstanceError, dataclass
from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.events.bus import EventBus
from src.core.events.events import CreatureCaptured, CreatureDefeated


@dataclass(frozen=True)
class _FakeEventA:
    value: int


@dataclass(frozen=True)
class _FakeEventB:
    value: str


class TestSubscribeAndEmit:
    async def test_handler_receives_event_and_session(self) -> None:
        bus = EventBus()
        received: list[tuple[Any, Any]] = []

        async def handler(event: _FakeEventA, session: AsyncSession) -> None:
            received.append((event, session))

        bus.subscribe(_FakeEventA, handler)
        session = AsyncMock(spec=AsyncSession)
        event = _FakeEventA(value=42)
        await bus.emit(event, session)

        assert len(received) == 1
        assert received[0][0] is event
        assert received[0][1] is session


class TestMultipleHandlers:
    async def test_multiple_handlers_called_in_order(self) -> None:
        bus = EventBus()
        call_order: list[int] = []

        async def handler_1(_event: _FakeEventA, _session: AsyncSession) -> None:
            call_order.append(1)

        async def handler_2(_event: _FakeEventA, _session: AsyncSession) -> None:
            call_order.append(2)

        async def handler_3(_event: _FakeEventA, _session: AsyncSession) -> None:
            call_order.append(3)

        bus.subscribe(_FakeEventA, handler_1)
        bus.subscribe(_FakeEventA, handler_2)
        bus.subscribe(_FakeEventA, handler_3)

        await bus.emit(_FakeEventA(value=1), AsyncMock(spec=AsyncSession))

        assert call_order == [1, 2, 3]


class TestNoHandlersNoError:
    async def test_emit_without_subscribers(self) -> None:
        bus = EventBus()
        await bus.emit(_FakeEventA(value=1), AsyncMock(spec=AsyncSession))


class TestHandlerExceptionPropagates:
    async def test_exception_from_handler_propagates(self) -> None:
        bus = EventBus()

        async def failing_handler(_event: _FakeEventA, _session: AsyncSession) -> None:
            msg = "handler failed"
            raise RuntimeError(msg)

        bus.subscribe(_FakeEventA, failing_handler)

        with pytest.raises(RuntimeError, match="handler failed"):
            await bus.emit(_FakeEventA(value=1), AsyncMock(spec=AsyncSession))


class TestDifferentEventTypes:
    async def test_handlers_called_only_for_matching_type(self) -> None:
        bus = EventBus()
        a_calls: list[_FakeEventA] = []
        b_calls: list[_FakeEventB] = []

        async def handler_a(event: _FakeEventA, _session: AsyncSession) -> None:
            a_calls.append(event)

        async def handler_b(event: _FakeEventB, _session: AsyncSession) -> None:
            b_calls.append(event)

        bus.subscribe(_FakeEventA, handler_a)
        bus.subscribe(_FakeEventB, handler_b)

        session = AsyncMock(spec=AsyncSession)
        await bus.emit(_FakeEventA(value=1), session)
        await bus.emit(_FakeEventB(value="hello"), session)

        assert len(a_calls) == 1
        assert a_calls[0].value == 1
        assert len(b_calls) == 1
        assert b_calls[0].value == "hello"


class TestEventDataclassFrozen:
    def test_creature_captured_is_immutable(self) -> None:
        event = CreatureCaptured(
            character_id=uuid4(),
            creature_id=uuid4(),
            species_id=uuid4(),
            map_id=None,
            is_shiny=False,
        )
        with pytest.raises(FrozenInstanceError):
            event.is_shiny = True  # type: ignore[misc]

    def test_creature_defeated_is_immutable(self) -> None:
        event = CreatureDefeated(
            character_id=uuid4(),
            creature_id=uuid4(),
            species_id=uuid4(),
            battle_id=uuid4(),
        )
        with pytest.raises(FrozenInstanceError):
            event.battle_id = uuid4()  # type: ignore[misc]
