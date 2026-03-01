from src.config import settings
from src.modules.auth.services.jwt_service import JWTService


def create_jwt_service() -> JWTService:
    """Create a JWTService from app settings (test helper replacing deleted factories.py)."""
    return JWTService(
        secret=settings.jwt.secret.get_secret_value(),
        algorithm=settings.jwt.algorithm,
        access_token_ttl_minutes=settings.jwt.access_token_ttl_minutes,
        refresh_token_ttl_days=settings.jwt.refresh_token_ttl_days,
        cookie_secure=settings.jwt.cookie_secure,
        cookie_samesite=settings.jwt.cookie_samesite,
    )
