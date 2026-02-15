from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.modules.auth.repositories import RoleRepository, UserRepository
from src.modules.auth.services.auth_service import AuthService
from src.modules.auth.services.ban_service import BanService
from src.modules.auth.services.jwt_service import JWTService
from src.modules.auth.services.rbac_service import RBACService
from src.modules.auth.services.telegram_auth_service import TelegramAuthService
from src.modules.auth.services.ton_proof_service import TonProofService


def create_jwt_service() -> JWTService:
    return JWTService(
        secret=settings.jwt.secret.get_secret_value(),
        algorithm=settings.jwt.algorithm,
        access_token_ttl_minutes=settings.jwt.access_token_ttl_minutes,
        refresh_token_ttl_days=settings.jwt.refresh_token_ttl_days,
        cookie_secure=settings.jwt.cookie_secure,
        cookie_samesite=settings.jwt.cookie_samesite,
    )


def create_ton_proof_service() -> TonProofService:
    return TonProofService(
        proof_ttl_seconds=settings.ton.proof_ttl_seconds,
        allowed_domains=settings.ton.allowed_domains,
    )


def create_telegram_auth_service() -> TelegramAuthService:
    return TelegramAuthService(
        bot_token=settings.telegram.bot_token.get_secret_value(),
        auth_ttl_seconds=settings.telegram.auth_ttl_seconds,
    )


def create_auth_service(session: AsyncSession) -> AuthService:
    user_repo = UserRepository(session)
    role_repo = RoleRepository(session)
    return AuthService(
        session=session,
        user_repo=user_repo,
        jwt_service=create_jwt_service(),
        ton_proof_service=create_ton_proof_service(),
        telegram_auth_service=create_telegram_auth_service(),
        rbac_service=RBACService(session, user_repo=user_repo, role_repo=role_repo),
    )


def create_ban_service(session: AsyncSession) -> BanService:
    return BanService(session=session, user_repo=UserRepository(session))


def create_rbac_service(session: AsyncSession) -> RBACService:
    return RBACService(
        session=session,
        user_repo=UserRepository(session),
        role_repo=RoleRepository(session),
    )
