from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.core.events.bus import EventBus


def register_event_handlers(event_bus: EventBus) -> None:
    """Register all event handlers at startup.

    Handlers are added as modules are implemented.
    """
