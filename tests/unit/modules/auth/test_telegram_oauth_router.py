import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.modules.auth.models import Permission, Role, User
from src.modules.auth.routers.telegram_oauth import _COOKIE_LINK_KEY, _resolve_link_user
from src.modules.auth.services.jwt_service import JWTService

_JWT_DEFAULTS = {
    "secret": "test-secret-key-that-is-32-bytes",
    "algorithm": "HS256",
    "access_token_ttl_minutes": 30,
    "refresh_token_ttl_days": 7,
    "cookie_secure": False,
    "cookie_samesite": "lax",
}


def _make_jwt_service() -> JWTService:
    return JWTService(**_JWT_DEFAULTS)  # type: ignore[arg-type]


def _make_user(user_id: uuid.UUID | None = None) -> User:
    uid = user_id or uuid.uuid4()
    perm_objs = [Permission(slug="test.perm", name="test.perm")]
    role = Role(slug="player", name="Player")
    role.permissions = perm_objs
    user = User(id=uid, public_key="a" * 64, wallet_addresses=[])
    user.roles = [role]
    return user


def _make_request(cookies: dict[str, str] | None = None) -> MagicMock:
    request = MagicMock()
    request.cookies = cookies or {}
    return request


@pytest.fixture
def jwt_service() -> JWTService:
    return _make_jwt_service()


class TestResolveLinkUser:
    async def test_no_cookie_returns_none(self, jwt_service: JWTService) -> None:
        request = _make_request()
        session = AsyncMock()
        result = await _resolve_link_user(request, jwt_service, session)
        assert result is None

    async def test_valid_jwt_returns_user(self, jwt_service: JWTService, monkeypatch: pytest.MonkeyPatch) -> None:
        user = _make_user()
        token = jwt_service.create_access_token(user.id, ["test.perm"])
        request = _make_request({_COOKIE_LINK_KEY: token})

        mock_repo = AsyncMock()
        mock_repo.get_by_id.return_value = user
        monkeypatch.setattr(
            "src.modules.auth.routers.telegram_oauth.UserRepository",
            lambda _session: mock_repo,
        )

        session = AsyncMock()
        result = await _resolve_link_user(request, jwt_service, session)
        assert result is not None
        assert result.id == user.id
        mock_repo.get_by_id.assert_awaited_once_with(user.id)

    async def test_expired_jwt_returns_none(self, jwt_service: JWTService) -> None:
        expired_service = JWTService(
            secret="test-secret-key-that-is-32-bytes",
            algorithm="HS256",
            access_token_ttl_minutes=-1,
            refresh_token_ttl_days=7,
            cookie_secure=False,
            cookie_samesite="lax",
        )
        user_id = uuid.uuid4()
        token = expired_service.create_access_token(user_id, [])
        request = _make_request({_COOKIE_LINK_KEY: token})

        session = AsyncMock()
        result = await _resolve_link_user(request, jwt_service, session)
        assert result is None

    async def test_invalid_jwt_returns_none(self, jwt_service: JWTService) -> None:
        request = _make_request({_COOKIE_LINK_KEY: "not-a-valid-token"})
        session = AsyncMock()
        result = await _resolve_link_user(request, jwt_service, session)
        assert result is None

    async def test_refresh_token_returns_none(self, jwt_service: JWTService) -> None:
        user_id = uuid.uuid4()
        token = jwt_service.create_refresh_token(user_id)
        request = _make_request({_COOKIE_LINK_KEY: token})
        session = AsyncMock()
        result = await _resolve_link_user(request, jwt_service, session)
        assert result is None

    async def test_user_not_found_returns_none(self, jwt_service: JWTService, monkeypatch: pytest.MonkeyPatch) -> None:
        user_id = uuid.uuid4()
        token = jwt_service.create_access_token(user_id, [])
        request = _make_request({_COOKIE_LINK_KEY: token})

        mock_repo = AsyncMock()
        mock_repo.get_by_id.return_value = None
        monkeypatch.setattr(
            "src.modules.auth.routers.telegram_oauth.UserRepository",
            lambda _session: mock_repo,
        )

        session = AsyncMock()
        result = await _resolve_link_user(request, jwt_service, session)
        assert result is None
