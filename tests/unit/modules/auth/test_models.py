import uuid
from datetime import UTC, datetime

from src.modules.auth.models import (
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)


class TestUserModel:
    def test_tablename(self) -> None:
        assert User.__tablename__ == "users"

    def test_nullable_fields_default_to_none(self) -> None:
        user = User()
        assert user.public_key is None
        assert user.telegram_id is None
        assert user.username is None
        assert user.banned_until is None
        assert user.ban_reason is None

    def test_is_banned_column_default(self) -> None:
        col = User.__table__.c.is_banned
        assert col.default is not None
        assert col.default.arg is False

    def test_wallet_addresses_server_default(self) -> None:
        col = User.__table__.c.wallet_addresses
        assert col.server_default is not None
        assert col.server_default.arg == "[]"

    def test_instantiation_with_values(self) -> None:
        pk = "a" * 64
        now = datetime.now(tz=UTC)
        user = User(
            public_key=pk,
            telegram_id=123456789,
            wallet_addresses=["addr1", "addr2"],
            username="player1",
            is_banned=True,
            banned_until=now,
            ban_reason="cheating",
        )
        assert user.public_key == pk
        assert user.telegram_id == 123456789
        assert user.wallet_addresses == ["addr1", "addr2"]
        assert user.username == "player1"
        assert user.is_banned is True
        assert user.banned_until == now
        assert user.ban_reason == "cheating"

    def test_role_slugs_empty_without_relationships(self) -> None:
        user = User()
        assert user.role_slugs == []

    def test_permission_slugs_empty_without_relationships(self) -> None:
        user = User()
        assert user.permission_slugs == []

    def test_permission_slugs_deduplicates_across_roles(self) -> None:
        shared_perm = Permission(slug="users.list", name="List Users")
        admin_only = Permission(slug="users.ban", name="Ban Users")
        mod_only = Permission(slug="users.mute", name="Mute Users")

        admin = Role(slug="admin", name="Administrator")
        admin.permissions = [shared_perm, admin_only]

        moderator = Role(slug="moderator", name="Moderator")
        moderator.permissions = [shared_perm, mod_only]

        user = User()
        user.roles = [admin, moderator]

        slugs = user.permission_slugs
        assert slugs == ["users.list", "users.ban", "users.mute"]
        assert len(slugs) == 3


class TestRoleModel:
    def test_tablename(self) -> None:
        assert Role.__tablename__ == "roles"

    def test_instantiation(self) -> None:
        role = Role(slug="admin", name="Administrator")
        assert role.slug == "admin"
        assert role.name == "Administrator"
        assert role.description is None


class TestPermissionModel:
    def test_tablename(self) -> None:
        assert Permission.__tablename__ == "permissions"

    def test_instantiation(self) -> None:
        perm = Permission(slug="users.ban", name="Ban Users")
        assert perm.slug == "users.ban"
        assert perm.name == "Ban Users"
        assert perm.description is None


class TestRolePermissionModel:
    def test_tablename(self) -> None:
        assert RolePermission.__tablename__ == "role_permissions"

    def test_instantiation_with_fk_fields(self) -> None:
        role_id = uuid.uuid4()
        perm_id = uuid.uuid4()
        rp = RolePermission(role_id=role_id, permission_id=perm_id)
        assert rp.role_id == role_id
        assert rp.permission_id == perm_id


class TestUserRoleModel:
    def test_tablename(self) -> None:
        assert UserRole.__tablename__ == "user_roles"

    def test_instantiation_with_fk_fields(self) -> None:
        user_id = uuid.uuid4()
        role_id = uuid.uuid4()
        ur = UserRole(user_id=user_id, role_id=role_id)
        assert ur.user_id == user_id
        assert ur.role_id == role_id
