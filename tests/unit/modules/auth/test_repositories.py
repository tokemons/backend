import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.modules.auth.models import Permission, Role, User
from src.modules.auth.repositories import RoleRepository, UserRepository


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


def _make_scalar_result(value: object) -> MagicMock:
    """Create a mock result whose .scalar_one_or_none() returns value."""
    result = MagicMock()
    result.scalar_one_or_none.return_value = value
    return result


def _make_scalars_result(values: list[object]) -> MagicMock:
    """Create a mock result whose .scalars().all() returns values."""
    result = MagicMock()
    scalars_mock = MagicMock()
    scalars_mock.all.return_value = values
    result.scalars.return_value = scalars_mock
    return result


class TestUserRepository:
    async def test_get_by_public_key(self, mock_session: AsyncMock) -> None:
        user = User(id=uuid.uuid4(), public_key="a" * 64)
        mock_session.execute.return_value = _make_scalar_result(user)

        repo = UserRepository(mock_session)
        found = await repo.get_by_public_key("a" * 64)

        assert found is user
        mock_session.execute.assert_awaited_once()

    async def test_get_by_telegram_id(self, mock_session: AsyncMock) -> None:
        user = User(id=uuid.uuid4(), telegram_id=123456789)
        mock_session.execute.return_value = _make_scalar_result(user)

        repo = UserRepository(mock_session)
        found = await repo.get_by_telegram_id(123456789)

        assert found is user
        mock_session.execute.assert_awaited_once()

    async def test_get_by_id_with_roles(self, mock_session: AsyncMock) -> None:
        perm = Permission(slug="users.ban", name="Ban Users")
        role = Role(slug="admin", name="Administrator")
        role.permissions = [perm]
        user = User(id=uuid.uuid4(), public_key="b" * 64)
        user.roles = [role]
        mock_session.execute.return_value = _make_scalar_result(user)

        repo = UserRepository(mock_session)
        found = await repo.get_by_id(user.id)

        assert found is not None
        assert found.role_slugs == ["admin"]
        assert found.permission_slugs == ["users.ban"]

    async def test_get_by_public_key_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = _make_scalar_result(None)

        repo = UserRepository(mock_session)
        found = await repo.get_by_public_key("nonexistent")

        assert found is None

    async def test_get_by_wallet_address(self, mock_session: AsyncMock) -> None:
        """Lines 41-43: get_by_wallet_address returns user when address matches."""
        user = User(id=uuid.uuid4(), wallet_addresses=["0:" + "ab" * 32])
        mock_session.execute.return_value = _make_scalar_result(user)

        repo = UserRepository(mock_session)
        found = await repo.get_by_wallet_address("0:" + "ab" * 32)

        assert found is user
        mock_session.execute.assert_awaited_once()

    async def test_get_by_wallet_address_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = _make_scalar_result(None)

        repo = UserRepository(mock_session)
        found = await repo.get_by_wallet_address("0:" + "ff" * 32)

        assert found is None


class TestRoleRepository:
    async def test_get_by_slug(self, mock_session: AsyncMock) -> None:
        role = Role(slug="player", name="Player")
        role.permissions = []
        mock_session.execute.return_value = _make_scalar_result(role)

        repo = RoleRepository(mock_session)
        found = await repo.get_by_slug("player")

        assert found is role
        mock_session.execute.assert_awaited_once()

    async def test_get_all_roles(self, mock_session: AsyncMock) -> None:
        r1 = Role(slug="player", name="Player")
        r2 = Role(slug="admin", name="Admin")
        mock_session.execute.return_value = _make_scalars_result([r1, r2])

        repo = RoleRepository(mock_session)
        roles = await repo.get_all_roles()

        assert len(roles) == 2
        assert roles[0] is r1

    async def test_get_permissions_for_role(self, mock_session: AsyncMock) -> None:
        role_id = uuid.uuid4()
        mock_session.execute.return_value = _make_scalars_result(["users.ban", "users.list"])

        repo = RoleRepository(mock_session)
        perms = await repo.get_permissions_for_role(role_id)

        assert perms == ["users.ban", "users.list"]

    async def test_get_by_id(self, mock_session: AsyncMock) -> None:
        """Lines 56-58: get_by_id returns role with permissions loaded."""
        role_id = uuid.uuid4()
        perm = Permission(slug="users.ban", name="Ban Users")
        role = Role(id=role_id, slug="admin", name="Admin")
        role.permissions = [perm]
        mock_session.execute.return_value = _make_scalar_result(role)

        repo = RoleRepository(mock_session)
        found = await repo.get_by_id(role_id)

        assert found is role
        assert found is not None
        assert found.slug == "admin"
        mock_session.execute.assert_awaited_once()

    async def test_get_by_id_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = _make_scalar_result(None)

        repo = RoleRepository(mock_session)
        found = await repo.get_by_id(uuid.uuid4())

        assert found is None
