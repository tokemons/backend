from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fastapi import FastAPI


def get_bot(app: FastAPI) -> Any:
    """Get aiogram Bot from app.state, or None if not configured."""
    return getattr(app.state, "bot", None)


def get_dispatcher(app: FastAPI) -> Any:
    """Get aiogram Dispatcher from app.state, or None if not configured."""
    return getattr(app.state, "bot_dispatcher", None)
