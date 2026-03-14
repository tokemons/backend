import functools
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

from dishka import make_async_container
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from sentry_sdk import init as sentry_init
from sentry_sdk.integrations.asyncio import AsyncioIntegration
from sentry_sdk.integrations.asyncpg import AsyncPGIntegration
from sentry_sdk.integrations.loguru import LoguruIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
from starlette.middleware.cors import CORSMiddleware
from starlette_dishka import StarletteProvider, setup_dishka

from src.config import settings
from src.core.api import core_router
from src.core.events import EventBus
from src.core.events.registry import register_event_handlers
from src.core.exceptions import AppError
from src.core.middleware import (
    EndpointRule,
    RateLimitConfig,
    RateLimitMiddleware,
    RequestIDMiddleware,
    SlidingWindowCounter,
)
from src.modules.auth.providers import AuthProvider, RequestProvider

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable
    from uuid import UUID


def _get_request_id(request: Request) -> str | None:
    """Extract request ID from request state if available."""
    return getattr(request.state, "request_id", None)


def _build_error_response(
    error: str,
    detail: str,
    request_id: str | None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build consistent error response format."""
    response: dict[str, Any] = {
        "error": error,
        "detail": detail,
    }
    if request_id:
        response["request_id"] = request_id
    if extra:
        response["extra"] = extra
    return response


async def app_exception_handler(request: Request, exc: AppError) -> JSONResponse:
    """Handle custom application exceptions."""
    return JSONResponse(
        status_code=exc.status_code,
        content=_build_error_response(
            error=exc.__class__.__name__,
            detail=exc.detail,
            request_id=_get_request_id(request),
            extra=exc.extra or None,
        ),
    )


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Handle request validation errors."""
    return JSONResponse(
        status_code=422,
        content=_build_error_response(
            error="ValidationError",
            detail="Request validation failed",
            request_id=_get_request_id(request),
            extra={"errors": exc.errors()},
        ),
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:  # noqa: ARG001
    """Handle unexpected exceptions."""
    return JSONResponse(
        status_code=500,
        content=_build_error_response(
            error="InternalServerError",
            detail="An unexpected error occurred",
            request_id=_get_request_id(request),
        ),
    )


def _make_turn_timeout_handler(
    container: object,
    event_bus: object,
) -> "Callable[[UUID], Awaitable[None]]":
    """Create turn-timeout callback closed over container & event_bus."""

    async def handle(battle_id: UUID) -> None:
        from src.modules.battles.services import battle_service
        from src.modules.battles.services.session_manager import battle_session_manager

        battle_session = battle_session_manager.get_session(battle_id)
        if battle_session is None:
            return

        # Determine who didn't submit an action
        timed_out_id: UUID | None
        if battle_session.initiator_action is None and battle_session.opponent_action is not None:
            timed_out_id = battle_session.initiator_id
        elif battle_session.opponent_action is None and battle_session.initiator_action is not None:
            timed_out_id = battle_session.opponent_id
        else:
            timed_out_id = battle_session.initiator_id

        if timed_out_id is None:
            return

        from src.core.ws.connection_manager import connection_manager
        from src.core.ws.models import WSResponse

        try:
            async with container() as scope:  # type: ignore[operator]
                from sqlalchemy.ext.asyncio import AsyncSession

                session = await scope.get(AsyncSession)
                result = await battle_service.forfeit_battle(
                    session,
                    battle_session_manager,
                    event_bus,  # type: ignore[arg-type]
                    timed_out_id,
                )
                await session.commit()

            winner_id = result.winner_character_id
            end_payload: dict[str, object] = {
                "winner_character_id": str(winner_id) if winner_id else None,
                "reason": "timeout",
                "battle_id": str(battle_session.battle_id),
            }
            end_msg = WSResponse(type="battle.end", payload=end_payload)
            for char_id in (battle_session.initiator_id, battle_session.opponent_id):
                if char_id is not None:
                    await connection_manager.send_to(char_id, end_msg)
        except Exception:
            import logging

            logging.getLogger(__name__).exception("Turn timeout handler failed for battle %s", battle_id)

    return handle


def _make_disconnect_timeout_handler(
    container: object,
    event_bus: object,
) -> "Callable[[UUID], Awaitable[None]]":
    """Create disconnect-timeout callback closed over container & event_bus."""

    async def handle(character_id: UUID) -> None:
        from src.modules.battles.services import battle_service
        from src.modules.battles.services.session_manager import battle_session_manager

        if not battle_session_manager.is_in_battle(character_id):
            return

        battle_session = battle_session_manager.get_session_for_character(character_id)
        if battle_session is None:
            return

        from src.core.ws.connection_manager import connection_manager
        from src.core.ws.models import WSResponse

        try:
            async with container() as scope:  # type: ignore[operator]
                from sqlalchemy.ext.asyncio import AsyncSession

                session = await scope.get(AsyncSession)
                result = await battle_service.forfeit_battle(
                    session,
                    battle_session_manager,
                    event_bus,  # type: ignore[arg-type]
                    character_id,
                )
                await session.commit()

            winner_id = result.winner_character_id
            end_payload: dict[str, object] = {
                "winner_character_id": str(winner_id) if winner_id else None,
                "reason": "disconnect",
                "battle_id": str(battle_session.battle_id),
            }
            end_msg = WSResponse(type="battle.end", payload=end_payload)
            for char_id in (battle_session.initiator_id, battle_session.opponent_id):
                if char_id is not None:
                    await connection_manager.send_to(char_id, end_msg)
        except Exception:
            import logging

            logging.getLogger(__name__).exception("Disconnect timeout handler failed for character %s", character_id)

    return handle


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    import asyncio
    import contextlib

    from src.core.ws.disconnect_manager import DisconnectManager
    from src.modules.battles.services.turn_timer import TurnTimerManager

    bot = getattr(app.state, "bot", None)
    if bot is not None:
        from src.modules.bot.setup import on_startup

        await on_startup(bot)

    # Setup turn timer
    on_timeout = _make_turn_timeout_handler(app.state.dishka_container, app.state.event_bus)
    turn_timer = TurnTimerManager(on_timeout=on_timeout)
    app.state.turn_timer = turn_timer

    # Setup disconnect manager
    on_disconnect = _make_disconnect_timeout_handler(app.state.dishka_container, app.state.event_bus)
    disconnect_manager = DisconnectManager(on_timeout=on_disconnect)
    app.state.disconnect_manager = disconnect_manager

    # Start background tasks
    from src.modules.battle_challenges.tasks import expire_challenges_loop

    task = asyncio.create_task(expire_challenges_loop(bot), name="expire_challenges")

    yield

    # Cancel background tasks
    turn_timer.cancel_all()
    disconnect_manager.cancel_all()
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task

    if bot is not None:
        from src.modules.bot.setup import on_shutdown

        await on_shutdown(bot)
    await app.state.dishka_container.close()


def _setup_bot(app: FastAPI) -> None:
    """Setup aiogram bot and dispatcher on app.state."""
    from src.modules.bot.setup import create_bot, create_dispatcher

    bot = create_bot()
    app.state.bot = bot
    app.state.bot_dispatcher = create_dispatcher() if bot else None

    if bot is not None:
        from src.modules.bot.webhook import bot_webhook_router

        app.include_router(bot_webhook_router, prefix="/v1")


def get_app() -> FastAPI:
    event_bus = EventBus()
    register_event_handlers(event_bus)

    if sentry_dsn := settings.sentry.dsn.get_secret_value():
        sentry_init(
            dsn=sentry_dsn,
            environment=settings.environment,
            enable_tracing=settings.sentry.enable_tracing,
            traces_sample_rate=settings.sentry.traces_sample_rate,
            profiles_sample_rate=settings.sentry.profiles_sample_rate,
            integrations=[
                AsyncioIntegration(),
                AsyncPGIntegration(),
                LoguruIntegration(),
                SqlalchemyIntegration(),
            ],
        )

    app = FastAPI(
        title=settings.project_title,
        description=settings.project_description,
        version="2.0.0",
        lifespan=lifespan,
        docs_url=None,
    )

    # Dishka: APP-scoped singletons + REQUEST-scoped services + Starlette context
    container = make_async_container(AuthProvider(), RequestProvider(), StarletteProvider())
    setup_dishka(container, app)

    # Register exception handlers
    app.add_exception_handler(AppError, app_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, generic_exception_handler)

    # Middleware order: last added runs first on request
    # 1. CORS (innermost - handles preflight)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors.allow_origins,
        allow_origin_regex=settings.cors.allow_origin_regex,
        allow_credentials=settings.cors.allow_credentials,
        allow_methods=settings.cors.allow_methods,
        allow_headers=settings.cors.allow_headers,
        expose_headers=settings.cors.expose_headers,
        max_age=settings.cors.max_age,
    )

    # 2. Rate limiting (reject early if rate limited)
    if settings.rate_limit.enabled:
        counter = SlidingWindowCounter(
            max_keys=settings.rate_limit.cache_max_size,
            key_ttl=settings.rate_limit.cache_ttl,
        )
        rl_config = RateLimitConfig(
            ip_limit=settings.rate_limit.ip.limit,
            ip_window=settings.rate_limit.ip.window_seconds,
            account_limit=settings.rate_limit.account.limit,
            account_window=settings.rate_limit.account.window_seconds,
            jwt_secret=settings.jwt.secret.get_secret_value(),
            jwt_algorithm=settings.jwt.algorithm,
            endpoint_rules=tuple(
                EndpointRule(
                    methods=frozenset(r.methods),
                    path_prefix=r.path_prefix,
                    bucket_name=r.bucket_name,
                    limit=r.limit,
                    window_seconds=r.window_seconds,
                )
                for r in settings.rate_limit.endpoint_rules
            ),
        )
        app.add_middleware(RateLimitMiddleware, counter=counter, config=rl_config)

    # 3. Request ID (outermost - runs first, generates/tracks request IDs)
    app.add_middleware(RequestIDMiddleware)

    app.state.event_bus = event_bus

    _setup_bot(app)

    app.include_router(core_router)

    # WebSocket endpoint (outside HTTP middleware stack)
    from src.core.ws.handler import websocket_handler

    app.add_api_websocket_route("/v1/ws/game", websocket_handler)

    # OpenAPI: inject BearerAuth security scheme
    from src.core.openapi import custom_openapi

    app.openapi = functools.partial(custom_openapi, app)  # type: ignore[method-assign]

    # Custom Swagger UI with TonConnect wallet button
    openapi_url = app.openapi_url or "/openapi.json"

    if settings.swagger_tonconnect_manifest_url or settings.swagger_telegram_oauth_enabled:
        from src.core.swagger import get_custom_swagger_ui_html

        @app.get("/docs", include_in_schema=False)
        async def custom_swagger_ui() -> HTMLResponse:
            return get_custom_swagger_ui_html(
                openapi_url=openapi_url,
                title=app.title + " - Swagger UI",
                tonconnect_manifest_url=settings.swagger_tonconnect_manifest_url,
                telegram_oauth_enabled=settings.swagger_telegram_oauth_enabled,
            )
    else:
        from fastapi.openapi.docs import get_swagger_ui_html as _default_swagger

        @app.get("/docs", include_in_schema=False)
        async def standard_swagger_ui() -> HTMLResponse:
            return _default_swagger(
                openapi_url=openapi_url,
                title=app.title + " - Swagger UI",
            )

    return app
