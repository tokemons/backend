from __future__ import annotations

import asyncio
import uuid
from unittest.mock import AsyncMock

from src.core.ws.disconnect_manager import DisconnectManager


class TestScheduleForfeit:
    async def test_creates_pending_task(self) -> None:
        callback = AsyncMock()
        dm = DisconnectManager(on_timeout=callback)
        char_id = uuid.uuid4()

        dm.schedule_forfeit(char_id, timeout=60)

        assert char_id in dm._tasks
        assert not dm._tasks[char_id].done()

        dm.cancel_all()

    async def test_replaces_existing_task(self) -> None:
        callback = AsyncMock()
        dm = DisconnectManager(on_timeout=callback)
        char_id = uuid.uuid4()

        dm.schedule_forfeit(char_id, timeout=60)
        first_task = dm._tasks[char_id]

        dm.schedule_forfeit(char_id, timeout=60)
        second_task = dm._tasks[char_id]
        await asyncio.sleep(0)  # Let event loop process cancellation

        assert first_task.cancelled()
        assert not second_task.done()

        dm.cancel_all()


class TestCancelForfeit:
    async def test_cancels_pending_task(self) -> None:
        callback = AsyncMock()
        dm = DisconnectManager(on_timeout=callback)
        char_id = uuid.uuid4()

        dm.schedule_forfeit(char_id, timeout=60)
        task = dm._tasks[char_id]

        dm.cancel_forfeit(char_id)
        await asyncio.sleep(0)  # Let event loop process cancellation

        assert task.cancelled()
        assert char_id not in dm._tasks

    async def test_noop_when_no_pending(self) -> None:
        callback = AsyncMock()
        dm = DisconnectManager(on_timeout=callback)

        dm.cancel_forfeit(uuid.uuid4())  # Should not raise


class TestCallbackFires:
    async def test_callback_fires_after_timeout(self) -> None:
        callback = AsyncMock()
        dm = DisconnectManager(on_timeout=callback)
        char_id = uuid.uuid4()

        dm.schedule_forfeit(char_id, timeout=0)
        await asyncio.sleep(0.05)

        callback.assert_awaited_once_with(char_id)
        assert char_id not in dm._tasks

    async def test_callback_does_not_fire_after_cancel(self) -> None:
        callback = AsyncMock()
        dm = DisconnectManager(on_timeout=callback)
        char_id = uuid.uuid4()

        dm.schedule_forfeit(char_id, timeout=0)
        dm.cancel_forfeit(char_id)
        await asyncio.sleep(0.05)

        callback.assert_not_awaited()


class TestCancelAll:
    async def test_cancels_all_tasks(self) -> None:
        callback = AsyncMock()
        dm = DisconnectManager(on_timeout=callback)

        ids = [uuid.uuid4() for _ in range(3)]
        for cid in ids:
            dm.schedule_forfeit(cid, timeout=60)

        tasks = list(dm._tasks.values())
        dm.cancel_all()
        await asyncio.sleep(0)  # Let event loop process cancellation

        assert len(dm._tasks) == 0
        for t in tasks:
            assert t.cancelled()
