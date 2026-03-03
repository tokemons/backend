"""FastAPI-specific Dishka integration without deprecated dishka.integrations.starlette.

Provides ``inject()`` and ``DishkaRoute`` — the same API as ``dishka.integrations.fastapi``,
but imports only from ``dishka.integrations.base`` (not deprecated).
"""

__all__ = [
    "DishkaRoute",
    "inject",
]

from dataclasses import dataclass
from enum import Enum
from inspect import (
    Parameter,
    isasyncgenfunction,
    iscoroutinefunction,
    signature,
)
from typing import TYPE_CHECKING, Annotated, Any, ParamSpec, TypeVar, get_type_hints

from dishka.integrations.base import default_parse_dependency, wrap_injection
from fastapi import Depends, Request, WebSocket
from fastapi.routing import APIRoute

if TYPE_CHECKING:
    from collections.abc import Callable

    from dishka import AsyncContainer, Container, DependencyKey

T = TypeVar("T")
P = ParamSpec("P")


DISHKA_REQUEST_PARAM = Parameter(
    name="___dishka_request",
    annotation=Request,
    kind=Parameter.KEYWORD_ONLY,
)
DISHKA_WEBSOCKET_PARAM = Parameter(
    name="___dishka_websocket",
    annotation=WebSocket,
    kind=Parameter.KEYWORD_ONLY,
)


class ContainerSource(Enum):
    REQUEST = "request"
    WEBSOCKET = "websocket"


@dataclass(frozen=True)
class ContainerResult:
    container: AsyncContainer | Container
    source: ContainerSource | None = None


def _async_depends(dependency: DependencyKey) -> Any:
    async def dishka_depends(request: Request) -> dependency:  # type: ignore[valid-type]
        return await request.state.dishka_container.get(  # type: ignore[no-any-return]
            dependency.type_hint,
            component=dependency.component,
        )

    return Annotated[dependency.type_hint, Depends(dishka_depends)]


def _replace_depends[**P, T](
    func: Callable[P, T],
    depends_factory: Callable[[DependencyKey], Any],
) -> Callable[P, T]:
    hints = get_type_hints(func, include_extras=True)
    func_signature = signature(func)

    new_params = []
    for name, param in func_signature.parameters.items():
        hint = hints.get(name, Any)
        dep = default_parse_dependency(param, hint)
        if dep is None:
            new_params.append(param)
            continue
        new_dep = depends_factory(dep)
        hints[name] = new_dep
        new_params.append(param.replace(annotation=new_dep))
    func.__signature__ = func_signature.replace(parameters=new_params)  # type: ignore[attr-defined]
    func.__annotations__ = hints
    return func


def _find_context_param[**P, T](func: Callable[P, T]) -> str | None:
    hints = get_type_hints(func, include_extras=True)
    func_signature = signature(func)

    request_hint = None
    websocket_hint = None

    for name, hint in hints.items():
        param = func_signature.parameters.get(name)
        if param is None:
            continue
        if default_parse_dependency(param, hint) is not None:
            continue
        if hint is Request:
            request_hint = name
        elif hint is WebSocket:
            websocket_hint = name

    return request_hint or websocket_hint


def _get_container_with_source(
    _: tuple[Any, ...],
    kwargs: dict[str, Any],
    *,
    param_name: str | None,
) -> ContainerResult:
    if param_name and param_name in kwargs:
        return ContainerResult(
            container=kwargs[param_name].state.dishka_container,
        )

    if DISHKA_REQUEST_PARAM.name in kwargs:
        return ContainerResult(
            container=kwargs[DISHKA_REQUEST_PARAM.name].state.dishka_container,
            source=ContainerSource.REQUEST,
        )

    return ContainerResult(
        container=kwargs[DISHKA_WEBSOCKET_PARAM.name].state.dishka_container,
        source=ContainerSource.WEBSOCKET,
    )


def _get_additional_params(
    param_name: str | None,
    source: ContainerSource,
) -> list[Parameter]:
    if param_name:
        return []

    if source == ContainerSource.REQUEST:
        return [DISHKA_REQUEST_PARAM]

    return [DISHKA_WEBSOCKET_PARAM]


def _wrap_fastapi_injection[**P, T](
    *,
    func: Callable[P, T],
    is_async: bool,
) -> Callable[P, T]:
    param_name = _find_context_param(func)

    additional_params: list[Parameter] = [] if param_name else [DISHKA_REQUEST_PARAM, DISHKA_WEBSOCKET_PARAM]

    def container_getter(
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
    ) -> AsyncContainer | Container:
        result = _get_container_with_source(
            args,
            kwargs,
            param_name=param_name,
        )

        additional_params[:] = _get_additional_params(
            param_name,
            result.source,  # type: ignore[arg-type]
        )

        return result.container

    return wrap_injection(  # type: ignore[call-overload,no-any-return]
        func=func,
        is_async=is_async,
        additional_params=additional_params,
        container_getter=container_getter,
    )


def inject[**P, T](func: Callable[P, T]) -> Callable[P, T]:
    """Wrap a FastAPI endpoint for Dishka dependency injection."""
    if not iscoroutinefunction(func) and not isasyncgenfunction(func):
        return _replace_depends(func, _async_depends)
    return _wrap_fastapi_injection(func=func, is_async=True)  # type: ignore[arg-type]


class DishkaRoute(APIRoute):
    """APIRoute subclass that automatically applies ``inject()`` to endpoints."""

    def __init__(
        self,
        path: str,
        endpoint: Callable[..., Any],
        **kwargs: Any,
    ) -> None:
        endpoint = inject(endpoint)
        super().__init__(path, endpoint, **kwargs)
