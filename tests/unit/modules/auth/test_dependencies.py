import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.core.exceptions import AuthenticationError, ForbiddenError
from src.modules.auth.dependencies import (
    _check_and_clear_expired_ban,
    _extract_token,
    get_current_user,
    get_optional_user,
    require_permission,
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
    jwt_service: JWTService | None = None,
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
    # Mock dishka container for _get_jwt_service
    mock_container = AsyncMock()
    if jwt_service is not None:
        mock_container.get.return_value = jwt_service
    request.state.dishka_container = mock_container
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


class TestGetCurrentUser:
    async def test_from_cookie(
        self,
        jwt_service: JWTService,
        mock_repo: AsyncMock,
        fake_session: AsyncMock,
    ) -> None:
        user = _make_user()
        token = jwt_service.create_access_token(user.id, user.permission_slugs)
        request = _make_request(cookie_token=token, jwt_service=jwt_service)
        mock_repo.get_by_id.return_value = user

        result = await get_current_user(request, fake_session)
        assert result.id == user.id

    async def test_from_header(
        self,
        jwt_service: JWTService,
        mock_repo: AsyncMock,
        fake_session: AsyncMock,
    ) -> None:
        user = _make_user()
        token = jwt_service.create_access_token(user.id, user.permission_slugs)
        request = _make_request(header_token=token, jwt_service=jwt_service)
        mock_repo.get_by_id.return_value = user

        result = await get_current_user(request, fake_session)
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
        request = _make_request(cookie_token=cookie_token, header_token=header_token, jwt_service=jwt_service)
        mock_repo.get_by_id.return_value = user

        result = await get_current_user(request, fake_session)
        assert result.id == user.id
        mock_repo.get_by_id.assert_awaited_once_with(user.id)

    async def test_no_token(self) -> None:
        request = _make_request()
        session = AsyncMock()
        with pytest.raises(AuthenticationError, match="No authentication token"):
            await get_current_user(request, session)

    async def test_invalid_token(self, jwt_service: JWTService) -> None:
        request = _make_request(cookie_token="invalid-token", jwt_service=jwt_service)
        session = AsyncMock()
        with pytest.raises(AuthenticationError):
            await get_current_user(request, session)

    async def test_banned_user(
        self,
        jwt_service: JWTService,
        mock_repo: AsyncMock,
        fake_session: AsyncMock,
    ) -> None:
        user = _make_user(is_banned=True, ban_reason="cheating")
        token = jwt_service.create_access_token(user.id, [])
        request = _make_request(cookie_token=token, jwt_service=jwt_service)
        mock_repo.get_by_id.return_value = user

        with pytest.raises(ForbiddenError, match="banned"):
            await get_current_user(request, fake_session)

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
        request = _make_request(cookie_token=token, jwt_service=jwt_service)
        mock_repo.get_by_id.return_value = user

        result = await get_current_user(request, fake_session)
        assert result.id == user.id
        assert user.is_banned is False


class TestGetOptionalUser:
    async def test_no_token_returns_none(self) -> None:
        request = _make_request()
        session = AsyncMock()
        result = await get_optional_user(request, session)
        assert result is None

    async def test_invalid_token_returns_none(self, jwt_service: JWTService) -> None:
        request = _make_request(cookie_token="invalid-token", jwt_service=jwt_service)
        session = AsyncMock()
        result = await get_optional_user(request, session)
        assert result is None

    async def test_valid_token_returns_user(
        self,
        jwt_service: JWTService,
        mock_repo: AsyncMock,
        fake_session: AsyncMock,
    ) -> None:
        user = _make_user()
        token = jwt_service.create_access_token(user.id, user.permission_slugs)
        request = _make_request(cookie_token=token, jwt_service=jwt_service)
        mock_repo.get_by_id.return_value = user

        result = await get_optional_user(request, fake_session)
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
        request = _make_request(cookie_token=token, jwt_service=jwt_service)
        mock_repo.get_by_id.return_value = user

        result = await get_optional_user(request, fake_session)
        assert result is None
