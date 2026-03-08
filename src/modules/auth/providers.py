from collections.abc import AsyncIterator

from dishka import Provider, Scope, provide
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.db.session import AsyncSessionMaker
from src.modules.auth.dependencies import resolve_current_user, resolve_optional_user
from src.modules.auth.models import User
from src.modules.auth.repositories import UserRepository
from src.modules.auth.services.auth_service import AuthService
from src.modules.auth.services.jwt_service import JWTService
from src.modules.auth.services.telegram_auth_service import TelegramAuthService
from src.modules.auth.services.telegram_mini_app_service import TelegramMiniAppService
from src.modules.auth.services.telegram_oauth_service import TelegramOAuthService
from src.modules.auth.services.ton_proof_service import TonProofService


class AuthProvider(Provider):
    """APP-scoped singletons: created once at startup."""

    @provide(scope=Scope.APP)
    def jwt_service(self) -> JWTService:
        return JWTService(
            secret=settings.jwt.secret.get_secret_value(),
            algorithm=settings.jwt.algorithm,
            access_token_ttl_minutes=settings.jwt.access_token_ttl_minutes,
            refresh_token_ttl_days=settings.jwt.refresh_token_ttl_days,
            cookie_secure=settings.jwt.cookie_secure,
            cookie_samesite=settings.jwt.cookie_samesite,
        )

    @provide(scope=Scope.APP)
    def ton_proof_service(self) -> TonProofService:
        return TonProofService(
            proof_ttl_seconds=settings.ton.proof_ttl_seconds,
            allowed_domains=settings.ton.allowed_domains,
        )

    @provide(scope=Scope.APP)
    def telegram_auth_service(self) -> TelegramAuthService:
        return TelegramAuthService(
            bot_token=settings.telegram.bot_token.get_secret_value(),
            auth_ttl_seconds=settings.telegram.auth_ttl_seconds,
        )

    @provide(scope=Scope.APP)
    def telegram_mini_app_service(self) -> TelegramMiniAppService:
        return TelegramMiniAppService(
            bot_token=settings.telegram.bot_token.get_secret_value(),
            auth_ttl_seconds=settings.telegram.auth_ttl_seconds,
        )

    @provide(scope=Scope.APP)
    def telegram_oauth_service(self) -> TelegramOAuthService:
        bot_token = settings.telegram.bot_token.get_secret_value()
        bot_id = bot_token.split(":")[0] if bot_token else ""
        return TelegramOAuthService(
            bot_id=bot_id,
            client_secret=settings.telegram.oauth_client_secret.get_secret_value(),
            allowed_hosts=settings.telegram.oauth_allowed_hosts,
            scopes="openid",
        )


class RequestProvider(Provider):
    """REQUEST-scoped: created per HTTP request."""

    @provide(scope=Scope.REQUEST)
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with AsyncSessionMaker() as session:
            yield session

    @provide(scope=Scope.REQUEST)
    def user_repository(self, session: AsyncSession) -> UserRepository:
        return UserRepository(session)

    @provide(scope=Scope.REQUEST)
    def auth_service(
        self,
        session: AsyncSession,
        user_repo: UserRepository,
        jwt_service: JWTService,
        ton_proof_service: TonProofService,
        telegram_auth_service: TelegramAuthService,
    ) -> AuthService:
        return AuthService(
            session=session,
            user_repo=user_repo,
            jwt_service=jwt_service,
            ton_proof_service=ton_proof_service,
            telegram_auth_service=telegram_auth_service,
        )

    @provide(scope=Scope.REQUEST)
    async def current_user(
        self,
        request: Request,
        session: AsyncSession,
        jwt_service: JWTService,
    ) -> User:
        return await resolve_current_user(request, session, jwt_service)

    @provide(scope=Scope.REQUEST)
    async def optional_user(
        self,
        request: Request,
        session: AsyncSession,
        jwt_service: JWTService,
    ) -> User | None:
        return await resolve_optional_user(request, session, jwt_service)
