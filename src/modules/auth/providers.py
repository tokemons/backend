from dishka import Provider, Scope, provide

from src.config import settings
from src.modules.auth.services.jwt_service import JWTService
from src.modules.auth.services.telegram_auth_service import TelegramAuthService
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
