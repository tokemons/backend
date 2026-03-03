from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Literal

import jwt

from src.core.exceptions import AuthenticationError

if TYPE_CHECKING:
    import uuid

    from fastapi.responses import Response

SameSitePolicy = Literal["lax", "strict", "none"]


class JWTService:
    def __init__(
        self,
        *,
        secret: str,
        algorithm: str,
        access_token_ttl_minutes: int,
        refresh_token_ttl_days: int,
        cookie_secure: bool,
        cookie_samesite: SameSitePolicy,
    ) -> None:
        self._secret = secret
        self._algorithm = algorithm
        self._access_ttl = timedelta(minutes=access_token_ttl_minutes)
        self._refresh_ttl = timedelta(days=refresh_token_ttl_days)
        self._cookie_secure = cookie_secure
        self._cookie_samesite = cookie_samesite

    def create_access_token(self, user_id: uuid.UUID, permissions: list[str]) -> str:
        now = datetime.now(tz=UTC)
        payload = {
            "sub": str(user_id),
            "permissions": permissions,
            "type": "access",
            "iat": now,
            "exp": now + self._access_ttl,
        }
        return jwt.encode(payload, self._secret, algorithm=self._algorithm)

    def create_refresh_token(self, user_id: uuid.UUID) -> str:
        now = datetime.now(tz=UTC)
        payload = {
            "sub": str(user_id),
            "type": "refresh",
            "iat": now,
            "exp": now + self._refresh_ttl,
        }
        return jwt.encode(payload, self._secret, algorithm=self._algorithm)

    def validate_token(self, token: str, expected_type: str = "access") -> dict[str, object]:
        try:
            payload: dict[str, object] = jwt.decode(token, self._secret, algorithms=[self._algorithm])
        except jwt.ExpiredSignatureError as exc:
            msg = "Token has expired"
            raise AuthenticationError(msg) from exc
        except jwt.InvalidTokenError as exc:
            msg = "Invalid token"
            raise AuthenticationError(msg) from exc

        token_type = payload.get("type")
        if token_type != expected_type:
            msg = f"Expected {expected_type} token, got {token_type}"
            raise AuthenticationError(msg)

        return payload

    def set_auth_cookies(self, response: Response, access_token: str, refresh_token: str) -> None:
        response.set_cookie(
            key="access_token",
            value=access_token,
            httponly=True,
            secure=self._cookie_secure,
            samesite=self._cookie_samesite,
            path="/",
            max_age=int(self._access_ttl.total_seconds()),
        )
        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            secure=self._cookie_secure,
            samesite=self._cookie_samesite,
            path="/",
            max_age=int(self._refresh_ttl.total_seconds()),
        )

    def clear_auth_cookies(self, response: Response) -> None:
        response.delete_cookie(key="access_token", path="/")
        response.delete_cookie(key="refresh_token", path="/")
