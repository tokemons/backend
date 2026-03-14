from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from loguru import logger

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable
    from uuid import UUID


class DisconnectManager:
    """Manages per-character disconnect grace periods. Calls on_timeout if player doesn't reconnect."""

    def __init__(self, on_timeout: Callable[[UUID], Awaitable[None]]) -> None:
        self._tasks: dict[UUID, asyncio.Task[None]] = {}
        self._on_timeout = on_timeout

    def schedule_forfeit(self, character_id: UUID, timeout: int = 30) -> None:
        self.cancel_forfeit(character_id)
        self._tasks[character_id] = asyncio.create_task(
            self._run(character_id, timeout),
            name=f"disconnect_forfeit_{character_id}",
        )

    def cancel_forfeit(self, character_id: UUID) -> None:
        task = self._tasks.pop(character_id, None)
        if task is not None:
            task.cancel()

    def cancel_all(self) -> None:
        for task in self._tasks.values():
            task.cancel()
        self._tasks.clear()

    async def _run(self, character_id: UUID, seconds: int) -> None:
        try:
            await asyncio.sleep(seconds)
        except asyncio.CancelledError:
            return
        self._tasks.pop(character_id, None)
        try:
            await self._on_timeout(character_id)
        except Exception:
            logger.opt(exception=True).warning("Disconnect timeout callback failed for character {}", character_id)
