from __future__ import annotations

from typing import Any

from src.core.types.dto import BaseDTO


class WSMessage(BaseDTO):
    type: str
    payload: dict[str, Any]
    request_id: str | None = None


class WSResponse(BaseDTO):
    type: str
    payload: dict[str, Any]
    request_id: str | None = None
    error: bool | None = None
