from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from loguru import logger

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from uuid import UUID


class TurnTimerManager:
    """Manages per-battle turn timers. Calls on_timeout when time expires."""

    def __init__(self, on_timeout: Callable[[UUID], Awaitable[None]]) -> None:
        self._timers: dict[UUID, asyncio.Task[None]] = {}
        self._on_timeout = on_timeout

    def start(self, battle_id: UUID, timeout: int = 60) -> None:
        self.cancel(battle_id)
        self._timers[battle_id] = asyncio.create_task(
            self._run(battle_id, timeout),
            name=f"turn_timer_{battle_id}",
        )

    def cancel(self, battle_id: UUID) -> None:
        task = self._timers.pop(battle_id, None)
        if task is not None:
            task.cancel()

    def cancel_all(self) -> None:
        for task in self._timers.values():
            task.cancel()
        self._timers.clear()

    async def _run(self, battle_id: UUID, seconds: int) -> None:
        try:
            await asyncio.sleep(seconds)
        except asyncio.CancelledError:
            return
        self._timers.pop(battle_id, None)
        try:
            await self._on_timeout(battle_id)
        except Exception:
            logger.opt(exception=True).warning("Turn timeout callback failed for battle {}", battle_id)
