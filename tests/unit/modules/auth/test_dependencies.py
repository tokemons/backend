import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.exceptions import AuthenticationError, ForbiddenError
from src.modules.auth.dependencies import (
    _check_and_clear_expired_ban,
    _extract_token,
    require_permission,
    resolve_current_user,
    resolve_optional_user,
)
from src.modules.auth.models import Permission, Role, User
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


def _make_user(
    *,
    is_banned: bool = False,
    banned_until: datetime | None = None,
    ban_reason: str | None = None,
    permissions: list[str] | None = None,
) -> User:
    perm_list = permissions or []
    perm_objs = [Permission(slug=p, name=p) for p in perm_list]
    role = Role(slug="player", name="Player")
    role.permissions = perm_objs
    user = User(
        id=uuid.uuid4(),
        public_key="a" * 64,
        wallet_addresses=[],
        is_banned=is_banned,
        banned_until=banned_until,
        ban_reason=ban_reason,
    )
    user.roles = [role]
    return user


def _make_request(
    *,
    cookie_token: str | None = None,
    header_token: str | None = None,
) -> MagicMock:
    request = MagicMock()
    cookies: dict[str, str] = {}
    if cookie_token:
        cookies["access_token"] = cookie_token
    request.cookies = cookies
    headers: dict[str, str] = {}
    if header_token:
        headers["Authorization"] = f"Bearer {header_token}"
    request.headers = headers
    return request


@pytest.fixture
def jwt_service() -> JWTService:
    return _make_jwt_service()


@pytest.fixture
def mock_repo(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    repo = AsyncMock()
    monkeypatch.setattr(
        "src.modules.auth.dependencies.UserRepository",
        lambda _session: repo,
    )
    return repo


@pytest.fixture
def fake_session() -> AsyncMock:
    return AsyncMock()


class TestExtractToken:
    def test_cookie_only(self) -> None:
        request = _make_request(cookie_token="cookie-tok")
        assert _extract_token(request) == "cookie-tok"

    def test_header_only(self) -> None:
        request = _make_request(header_token="header-tok")
        assert _extract_token(request) == "header-tok"

    def test_cookie_priority_over_header(self) -> None:
        request = _make_request(cookie_token="cookie-tok", header_token="header-tok")
        assert _extract_token(request) == "cookie-tok"

    def test_no_token(self) -> None:
        request = _make_request()
        assert _extract_token(request) is None


class TestCheckAndClearExpiredBan:
    async def test_not_banned(self) -> None:
        user = _make_user()
        session = AsyncMock()
        await _check_and_clear_expired_ban(user, session)
        session.flush.assert_not_awaited()

    async def test_permanently_banned(self) -> None:
        user = _make_user(is_banned=True, ban_reason="cheating")
        session = AsyncMock()
        with pytest.raises(ForbiddenError, match="banned"):
            await _check_and_clear_expired_ban(user, session)

    async def test_temp_ban_active(self) -> None:
        user = _make_user(
            is_banned=True,
            banned_until=datetime.now(tz=UTC) + timedelta(hours=24),
            ban_reason="spam",
        )
        session = AsyncMock()
        with pytest.raises(ForbiddenError, match="banned"):
            await _check_and_clear_expired_ban(user, session)

    async def test_temp_ban_expired_clears_fields(self) -> None:
        user = _make_user(
            is_banned=True,
            banned_until=datetime.now(tz=UTC) - timedelta(hours=1),
            ban_reason="spam",
        )
        session = AsyncMock()
        await _check_and_clear_expired_ban(user, session)
        assert user.is_banned is False
        assert user.banned_until is None
        assert user.ban_reason is None
        session.flush.assert_awaited_once()


class TestRequirePermission:
    def test_has_permission(self) -> None:
        user = _make_user(permissions=["users.list", "users.ban"])
        require_permission(user, "users.list")  # should not raise

    def test_missing_permission(self) -> None:
        user = _make_user(permissions=["users.list"])
        with pytest.raises(ForbiddenError, match="Missing required permission"):
            require_permission(user, "users.ban")


class TestResolveCurrentUser:
    async def test_from_cookie(
        self,
        jwt_service: JWTService,
        mock_repo: AsyncMock,
        fake_session: AsyncMock,
    ) -> None:
        user = _make_user()
        token = jwt_service.create_access_token(user.id, user.permission_slugs)
        request = _make_request(cookie_token=token)
        mock_repo.get_by_id.return_value = user

        result = await resolve_current_user(request, fake_session, jwt_service)
        assert result.id == user.id

    async def test_from_header(
        self,
        jwt_service: JWTService,
        mock_repo: AsyncMock,
        fake_session: AsyncMock,
    ) -> None:
        user = _make_user()
        token = jwt_service.create_access_token(user.id, user.permission_slugs)
        request = _make_request(header_token=token)
        mock_repo.get_by_id.return_value = user

        result = await resolve_current_user(request, fake_session, jwt_service)
        assert result.id == user.id

    async def test_cookie_priority(
        self,
        jwt_service: JWTService,
        mock_repo: AsyncMock,
        fake_session: AsyncMock,
    ) -> None:
        user = _make_user()
        cookie_token = jwt_service.create_access_token(user.id, user.permission_slugs)
        other_user = _make_user()
        header_token = jwt_service.create_access_token(other_user.id, [])
        request = _make_request(cookie_token=cookie_token, header_token=header_token)
        mock_repo.get_by_id.return_value = user

        result = await resolve_current_user(request, fake_session, jwt_service)
        assert result.id == user.id
        mock_repo.get_by_id.assert_awaited_once_with(user.id)

    async def test_no_token(self, jwt_service: JWTService) -> None:
        request = _make_request()
        session = AsyncMock()
        with pytest.raises(AuthenticationError, match="No authentication token"):
            await resolve_current_user(request, session, jwt_service)

    async def test_invalid_token(self, jwt_service: JWTService) -> None:
        request = _make_request(cookie_token="invalid-token")
        session = AsyncMock()
        with pytest.raises(AuthenticationError):
            await resolve_current_user(request, session, jwt_service)

    async def test_invalid_token_sub_not_string(
        self,
        fake_session: AsyncMock,
    ) -> None:
        """Token with non-string sub raises AuthenticationError."""
        mock_jwt = MagicMock(spec=JWTService)
        mock_jwt.validate_token.return_value = {"sub": 12345, "type": "access"}
        request = _make_request(cookie_token="some-token")

        with pytest.raises(AuthenticationError, match="Invalid token payload"):
            await resolve_current_user(request, fake_session, mock_jwt)

    async def test_user_not_found_by_token_sub(
        self,
        jwt_service: JWTService,
        mock_repo: AsyncMock,
        fake_session: AsyncMock,
    ) -> None:
        """Valid token but user not in DB raises AuthenticationError."""
        user_id = uuid.uuid4()
        token = jwt_service.create_access_token(user_id, [])
        request = _make_request(cookie_token=token)
        mock_repo.get_by_id.return_value = None

        with pytest.raises(AuthenticationError, match="User not found"):
            await resolve_current_user(request, fake_session, jwt_service)

    async def test_banned_user(
        self,
        jwt_service: JWTService,
        mock_repo: AsyncMock,
        fake_session: AsyncMock,
    ) -> None:
        user = _make_user(is_banned=True, ban_reason="cheating")
        token = jwt_service.create_access_token(user.id, [])
        request = _make_request(cookie_token=token)
        mock_repo.get_by_id.return_value = user

        with pytest.raises(ForbiddenError, match="banned"):
            await resolve_current_user(request, fake_session, jwt_service)

    async def test_temp_ban_expired(
        self,
        jwt_service: JWTService,
        mock_repo: AsyncMock,
        fake_session: AsyncMock,
    ) -> None:
        user = _make_user(
            is_banned=True,
            banned_until=datetime.now(tz=UTC) - timedelta(hours=1),
            ban_reason="spam",
        )
        token = jwt_service.create_access_token(user.id, [])
        request = _make_request(cookie_token=token)
        mock_repo.get_by_id.return_value = user

        result = await resolve_current_user(request, fake_session, jwt_service)
        assert result.id == user.id
        assert user.is_banned is False


class TestResolveOptionalUser:
    async def test_no_token_returns_none(self, jwt_service: JWTService) -> None:
        request = _make_request()
        session = AsyncMock()
        result = await resolve_optional_user(request, session, jwt_service)
        assert result is None

    async def test_invalid_token_returns_none(self, jwt_service: JWTService) -> None:
        request = _make_request(cookie_token="invalid-token")
        session = AsyncMock()
        result = await resolve_optional_user(request, session, jwt_service)
        assert result is None

    async def test_valid_token_returns_user(
        self,
        jwt_service: JWTService,
        mock_repo: AsyncMock,
        fake_session: AsyncMock,
    ) -> None:
        user = _make_user()
        token = jwt_service.create_access_token(user.id, user.permission_slugs)
        request = _make_request(cookie_token=token)
        mock_repo.get_by_id.return_value = user

        result = await resolve_optional_user(request, fake_session, jwt_service)
        assert result is not None
        assert result.id == user.id

    async def test_banned_user_returns_none(
        self,
        jwt_service: JWTService,
        mock_repo: AsyncMock,
        fake_session: AsyncMock,
    ) -> None:
        user = _make_user(is_banned=True, ban_reason="cheating")
        token = jwt_service.create_access_token(user.id, [])
        request = _make_request(cookie_token=token)
        mock_repo.get_by_id.return_value = user

        result = await resolve_optional_user(request, fake_session, jwt_service)
        assert result is None
