from __future__ import annotations

import asyncio
import uuid
from unittest.mock import AsyncMock

from src.modules.battles.services.turn_timer import TurnTimerManager


class TestTurnTimerManager:
    async def test_start_creates_task_and_calls_on_timeout_after_delay(self) -> None:
        on_timeout = AsyncMock()
        manager = TurnTimerManager(on_timeout)
        battle_id = uuid.uuid4()

        manager.start(battle_id, timeout=0)
        await asyncio.sleep(0.05)

        on_timeout.assert_awaited_once_with(battle_id)
        assert battle_id not in manager._timers

    async def test_start_cancels_previous_timer_for_same_battle(self) -> None:
        on_timeout = AsyncMock()
        manager = TurnTimerManager(on_timeout)
        battle_id = uuid.uuid4()

        manager.start(battle_id, timeout=10)
        first_task = manager._timers[battle_id]

        manager.start(battle_id, timeout=10)
        second_task = manager._timers[battle_id]

        await asyncio.sleep(0)  # let cancellation propagate
        assert first_task.cancelled()
        assert first_task is not second_task
        manager.cancel_all()

    async def test_cancel_stops_timer(self) -> None:
        on_timeout = AsyncMock()
        manager = TurnTimerManager(on_timeout)
        battle_id = uuid.uuid4()

        manager.start(battle_id, timeout=10)
        task = manager._timers[battle_id]

        manager.cancel(battle_id)
        await asyncio.sleep(0)  # let cancellation propagate

        assert task.cancelled()
        assert battle_id not in manager._timers
        on_timeout.assert_not_awaited()

    async def test_cancel_noop_if_no_timer(self) -> None:
        on_timeout = AsyncMock()
        manager = TurnTimerManager(on_timeout)

        manager.cancel(uuid.uuid4())
        on_timeout.assert_not_awaited()

    async def test_cancel_all_cancels_everything(self) -> None:
        on_timeout = AsyncMock()
        manager = TurnTimerManager(on_timeout)

        ids = [uuid.uuid4() for _ in range(3)]
        for bid in ids:
            manager.start(bid, timeout=10)

        tasks = list(manager._timers.values())
        manager.cancel_all()
        await asyncio.sleep(0)  # let cancellation propagate

        assert manager._timers == {}
        for t in tasks:
            assert t.cancelled()

    async def test_run_handles_callback_exception_gracefully(self) -> None:
        on_timeout = AsyncMock(side_effect=RuntimeError("boom"))
        manager = TurnTimerManager(on_timeout)
        battle_id = uuid.uuid4()

        manager.start(battle_id, timeout=0)
        await asyncio.sleep(0.05)

        on_timeout.assert_awaited_once_with(battle_id)
        assert battle_id not in manager._timers
