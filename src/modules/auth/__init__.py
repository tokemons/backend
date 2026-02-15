"""Authentication & authorization module."""

from src.modules.auth.dependencies import CurrentUser, DBSession, OptionalUser, require_permission
from src.modules.auth.routers import router

__all__ = (
    "CurrentUser",
    "DBSession",
    "OptionalUser",
    "require_permission",
    "router",
)
