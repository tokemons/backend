from collections.abc import Callable, Coroutine
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

type EventHandler[E] = Callable[[E, AsyncSession], Coroutine[Any, Any, None]]


class EventBus:
    """In-process async event bus. Handlers run in the same session/transaction."""

    _handlers: dict[type, list[EventHandler[Any]]]

    def __init__(self) -> None:
        self._handlers = {}

    def subscribe[E](self, event_type: type[E], handler: EventHandler[E]) -> None:
        """Register a handler for an event type."""
        self._handlers.setdefault(event_type, []).append(handler)

    async def emit[E](self, event: E, session: AsyncSession) -> None:
        """Emit an event. All handlers run in the same session/transaction.

        If any handler raises, the exception propagates and the
        calling code's transaction will roll back.
        """
        handlers = self._handlers.get(type(event), [])
        for handler in handlers:
            await handler(event, session)
