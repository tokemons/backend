"""OpenAPI security scheme integration for Dishka-based authentication.

Automatically classifies endpoints as requiring, optionally accepting,
or not needing authentication based on ``FromDishka[User]`` / ``FromDishka[User | None]``
type hints, and injects the appropriate OpenAPI security markers.
"""

from __future__ import annotations

import types
from typing import TYPE_CHECKING, Annotated, Any, Literal, get_args, get_origin, get_type_hints

from dishka.entities.key import _FromComponent  # pyright: ignore[reportPrivateUsage]
from dishka.integrations.fastapi import DishkaRoute, inject
from fastapi.openapi.utils import get_openapi
from loguru import logger

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI


def _get_user_class() -> type:
    """Lazy import to avoid circular dependency (openapi → auth.models → auth.routers → openapi)."""
    from src.modules.auth.models import User

    return User


BEARER_AUTH_SCHEME: dict[str, Any] = {
    "type": "http",
    "scheme": "bearer",
    "bearerFormat": "JWT",
}

AuthLevel = Literal["required", "optional", "public"]

_SECURITY_REQUIRED: list[dict[str, list[str]]] = [{"BearerAuth": []}]
_SECURITY_OPTIONAL: list[dict[str, list[str]]] = [{}, {"BearerAuth": []}]


def _classify_endpoint_auth(endpoint: Callable[..., Any]) -> AuthLevel:
    """Classify an endpoint's authentication requirement by inspecting type hints.

    Returns:
        ``"required"``  — has ``FromDishka[User]``
        ``"optional"``  — has ``FromDishka[User | None]``
        ``"public"``    — no ``User`` dependency via Dishka
    """
    user_cls = _get_user_class()

    try:
        hints = get_type_hints(endpoint, include_extras=True)
    except Exception:
        logger.warning("Failed to resolve type hints for endpoint {!r}, treating as public", endpoint.__name__)
        return "public"

    for name, hint in hints.items():
        if name == "return":
            continue

        if get_origin(hint) is not Annotated:
            continue

        args = get_args(hint)
        inner_type = args[0]
        metadata = args[1:]

        if not any(isinstance(m, _FromComponent) for m in metadata):
            continue

        # FromDishka[User] → inner_type is User
        if inner_type is user_cls:
            return "required"

        # FromDishka[User | None] → inner_type is UnionType containing User and None
        if isinstance(inner_type, types.UnionType):
            union_args = get_args(inner_type)
            non_none = [a for a in union_args if a is not type(None)]
            if len(non_none) == 1 and non_none[0] is user_cls:
                return "optional"

    return "public"


class AuthAwareDishkaRoute(DishkaRoute):
    """DishkaRoute subclass that sets OpenAPI security markers automatically."""

    def __init__(
        self,
        path: str,
        endpoint: Callable[..., Any],
        **kwargs: Any,
    ) -> None:
        # Classify BEFORE inject() mutates annotations
        auth_level = _classify_endpoint_auth(endpoint)

        if auth_level != "public":
            security = _SECURITY_REQUIRED if auth_level == "required" else _SECURITY_OPTIONAL
            openapi_extra: dict[str, Any] = kwargs.get("openapi_extra") or {}
            openapi_extra["security"] = security
            kwargs["openapi_extra"] = openapi_extra

        # DishkaRoute.__init__ calls inject() then super().__init__()
        endpoint = inject(endpoint)
        # Skip DishkaRoute.__init__ to avoid double inject — call APIRoute directly
        super(DishkaRoute, self).__init__(path, endpoint, **kwargs)


def custom_openapi(app: FastAPI) -> dict[str, Any]:
    """Override FastAPI's openapi() to inject BearerAuth security scheme."""
    if app.openapi_schema:
        return app.openapi_schema

    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )

    schema.setdefault("components", {})
    schema["components"].setdefault("securitySchemes", {})
    schema["components"]["securitySchemes"]["BearerAuth"] = BEARER_AUTH_SCHEME

    app.openapi_schema = schema
    return schema
