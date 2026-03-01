"""Authentication & authorization module."""

from src.modules.auth.dependencies import require_permission
from src.modules.auth.routers import router

__all__ = (
    "require_permission",
    "router",
)
