import hashlib
import hmac
import time
import uuid
from typing import TYPE_CHECKING

import pytest
from fastapi import status
from sqlalchemy import select

from src.config import settings
from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from tests.integration.conftest import create_jwt_service

if TYPE_CHECKING:
    from httpx import AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession

_BOT_TOKEN = settings.telegram.bot_token.get_secret_value()


def _make_telegram_auth_data(
    *,
    bot_token: str = _BOT_TOKEN,
    telegram_id: int = 123456789,
    first_name: str = "John",
    username: str | None = None,
) -> dict[str, object]:
    auth_date = int(time.time())
    data_fields: dict[str, object] = {
        "id": telegram_id,
        "first_name": first_name,
        "auth_date": auth_date,
    }
    if username is not None:
        data_fields["username"] = username

    check_items = sorted(f"{k}={v}" for k, v in data_fields.items() if v is not None)
    data_check_string = "\n".join(check_items)
    secret_key = hashlib.sha256(bot_token.encode()).digest()
    computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

    return {**data_fields, "hash": computed_hash}


async def _create_user_with_permissions(
    session: AsyncSession,
    *,
    permission_slugs: list[str],
    role_slug: str = "admin",
    telegram_id: int | None = None,
    public_key: str | None = None,
) -> tuple[User, list[str]]:
    user = User(
        id=uuid.uuid4(),
        telegram_id=telegram_id,
        public_key=public_key,
        wallet_addresses=[],
    )
    session.add(user)
    await session.flush()

    role = Role(id=uuid.uuid4(), slug=role_slug, name=role_slug.title())
    session.add(role)
    await session.flush()

    for slug in permission_slugs:
        perm = Permission(id=uuid.uuid4(), slug=slug, name=slug)
        session.add(perm)
        await session.flush()
        session.add(RolePermission(role_id=role.id, permission_id=perm.id))
        await session.flush()

    session.add(UserRole(user_id=user.id, role_id=role.id))
    await session.flush()

    await session.refresh(user)
    return user, permission_slugs


def _auth_cookies(user_id: uuid.UUID, permissions: list[str]) -> dict[str, str]:
    jwt_service = create_jwt_service()
    token = jwt_service.create_access_token(user_id, permissions)
    return {"access_token": token}


@pytest.fixture(autouse=True)
async def _seed_player_role(session: AsyncSession) -> None:
    role = Role(id=uuid.uuid4(), slug="player", name="Player")
    session.add(role)
    await session.flush()


async def test_get_user_by_id(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, admin_perms = await _create_user_with_permissions(
        session,
        permission_slugs=["users.read"],
        role_slug="admin_read",
        public_key="a" * 64,
    )
    admin_cookies = _auth_cookies(admin.id, admin_perms)

    # Create a target user via Telegram login
    auth_data = _make_telegram_auth_data(telegram_id=700000001)
    login_resp = await api_client.post("/v1/auth/telegram", json=auth_data)
    assert login_resp.status_code == status.HTTP_200_OK

    target_access = login_resp.cookies.get("access_token")
    assert target_access
    api_client.cookies = {"access_token": target_access}
    me_resp = await api_client.get("/v1/auth/me")
    target_id = me_resp.json()["id"]

    # Get user by ID
    api_client.cookies = admin_cookies
    response = await api_client.get(f"/v1/users/{target_id}")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["id"] == target_id
    assert data["telegram_id"] == 700000001


async def test_get_user_not_found(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, admin_perms = await _create_user_with_permissions(
        session,
        permission_slugs=["users.read"],
        role_slug="admin_read2",
        public_key="b" * 64,
    )
    api_client.cookies = _auth_cookies(admin.id, admin_perms)

    fake_id = uuid.uuid4()
    response = await api_client.get(f"/v1/users/{fake_id}")
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_get_user_no_permission(api_client: AsyncClient, session: AsyncSession) -> None:
    user, user_perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="noperm_read",
        public_key="c" * 64,
    )
    api_client.cookies = _auth_cookies(user.id, user_perms)

    response = await api_client.get(f"/v1/users/{user.id}")
    assert response.status_code == status.HTTP_403_FORBIDDEN


async def test_assign_role(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, admin_perms = await _create_user_with_permissions(
        session,
        permission_slugs=["roles.assign"],
        role_slug="admin_assign",
        public_key="d" * 64,
    )
    admin_cookies = _auth_cookies(admin.id, admin_perms)

    # Create a target user
    auth_data = _make_telegram_auth_data(telegram_id=700000002)
    login_resp = await api_client.post("/v1/auth/telegram", json=auth_data)
    assert login_resp.status_code == status.HTTP_200_OK

    target_access = login_resp.cookies.get("access_token")
    assert target_access
    api_client.cookies = {"access_token": target_access}
    me_resp = await api_client.get("/v1/auth/me")
    target_id = me_resp.json()["id"]

    # Assign the admin_assign role to the target user
    api_client.cookies = admin_cookies
    response = await api_client.post(
        f"/v1/users/{target_id}/roles",
        json={"role_slug": "admin_assign"},
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["detail"] == "ok"


async def test_assign_role_no_permission(api_client: AsyncClient, session: AsyncSession) -> None:
    user, user_perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="noperm_assign",
        public_key="e" * 64,
    )
    api_client.cookies = _auth_cookies(user.id, user_perms)

    response = await api_client.post(
        f"/v1/users/{user.id}/roles",
        json={"role_slug": "player"},
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN


async def test_revoke_role(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, admin_perms = await _create_user_with_permissions(
        session,
        permission_slugs=["roles.assign"],
        role_slug="admin_revoke",
        public_key="f" * 64,
    )
    admin_cookies = _auth_cookies(admin.id, admin_perms)

    # Create a target user via login (gets 'player' role)
    auth_data = _make_telegram_auth_data(telegram_id=700000003)
    login_resp = await api_client.post("/v1/auth/telegram", json=auth_data)
    assert login_resp.status_code == status.HTTP_200_OK

    target_access = login_resp.cookies.get("access_token")
    assert target_access
    api_client.cookies = {"access_token": target_access}
    me_resp = await api_client.get("/v1/auth/me")
    target_id = me_resp.json()["id"]

    # Assign another role first, then revoke it
    api_client.cookies = admin_cookies
    assign_resp = await api_client.post(
        f"/v1/users/{target_id}/roles",
        json={"role_slug": "admin_revoke"},
    )
    assert assign_resp.status_code == status.HTTP_200_OK

    # Look up the role id from the DB

    result = await session.execute(select(Role).where(Role.slug == "admin_revoke"))
    admin_role = result.scalar_one()

    revoke_resp = await api_client.delete(f"/v1/users/{target_id}/roles/{admin_role.id}")
    assert revoke_resp.status_code == status.HTTP_200_OK
    assert revoke_resp.json()["detail"] == "ok"


async def test_telegram_login_with_invalid_hash(api_client: AsyncClient) -> None:
    auth_data = _make_telegram_auth_data(telegram_id=700000004)
    auth_data["hash"] = "0" * 64
    response = await api_client.post("/v1/auth/telegram", json=auth_data)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_telegram_oauth_callback_missing_code(api_client: AsyncClient) -> None:
    """Callback with matching state but no code returns OAuth Error."""
    api_client.cookies = {"oauth_state": "test-state", "oauth_verifier": "verifier"}
    response = await api_client.get(
        "/v1/auth/telegram/callback",
        params={"state": "test-state"},
    )
    assert response.status_code == status.HTTP_200_OK
    assert "error" in response.text.lower() or "Error" in response.text
