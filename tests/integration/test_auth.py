import hashlib
import hmac
import json
import time
import uuid
from typing import TYPE_CHECKING
from unittest.mock import patch
from urllib.parse import urlencode

import pytest
from fastapi import status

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
    """Create a user with the given permissions directly in the DB.

    Returns (user, permission_slugs) to avoid lazy loading outside async context.
    """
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
    """Create access_token cookie for the given user."""
    jwt_service = create_jwt_service()
    token = jwt_service.create_access_token(user_id, permissions)
    return {"access_token": token}


@pytest.fixture(autouse=True)
async def _seed_player_role(session: AsyncSession) -> None:
    """Ensure the 'player' role exists for AuthService._create_user."""
    role = Role(id=uuid.uuid4(), slug="player", name="Player")
    session.add(role)
    await session.flush()


async def test_telegram_login_flow(api_client: AsyncClient) -> None:
    auth_data = _make_telegram_auth_data()
    response = await api_client.post("/v1/auth/telegram", json=auth_data)
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert "access_token" in response.cookies
    assert "refresh_token" in response.cookies


async def test_ton_proof_flow(api_client: AsyncClient) -> None:
    fake_public_key = "a" * 64
    proof_data = {
        "address": "0:" + "0" * 64,
        "proof": {
            "domain": "example.com",
            "timestamp": int(time.time()),
            "payload": "test-payload",
            "signature": "AAAA",
            "state_init": "AAAA",
        },
    }
    with patch(
        "src.modules.auth.services.ton_proof_service.TonProofService.verify",
        return_value=fake_public_key,
    ):
        response = await api_client.post("/v1/auth/ton-proof", json=proof_data)
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert "access_token" in response.cookies
    assert "refresh_token" in response.cookies


async def test_refresh_token(api_client: AsyncClient) -> None:
    auth_data = _make_telegram_auth_data(telegram_id=200000001)
    login_resp = await api_client.post("/v1/auth/telegram", json=auth_data)
    assert login_resp.status_code == status.HTTP_200_OK

    refresh_tok = login_resp.cookies.get("refresh_token")
    assert refresh_tok

    api_client.cookies = {"refresh_token": refresh_tok}
    response = await api_client.post("/v1/auth/refresh")
    assert response.status_code == status.HTTP_200_OK
    assert "access_token" in response.json()


async def test_refresh_token_missing(api_client: AsyncClient) -> None:
    response = await api_client.post("/v1/auth/refresh")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_logout_clears_cookies(api_client: AsyncClient) -> None:
    auth_data = _make_telegram_auth_data(telegram_id=200000002)
    login_resp = await api_client.post("/v1/auth/telegram", json=auth_data)
    assert login_resp.status_code == status.HTTP_200_OK

    access_tok = login_resp.cookies.get("access_token")
    assert access_tok

    api_client.cookies = {"access_token": access_tok}
    response = await api_client.post("/v1/auth/logout")
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"detail": "ok"}
    # Verify Set-Cookie headers contain deletion directives
    set_cookie_headers = response.headers.get_list("set-cookie")
    cookie_names = [h.split("=")[0].strip() for h in set_cookie_headers]
    assert "access_token" in cookie_names
    assert "refresh_token" in cookie_names


async def test_get_me_authenticated(api_client: AsyncClient) -> None:
    auth_data = _make_telegram_auth_data(telegram_id=200000003, username="testuser")
    login_resp = await api_client.post("/v1/auth/telegram", json=auth_data)
    assert login_resp.status_code == status.HTTP_200_OK

    access_tok = login_resp.cookies.get("access_token")
    assert access_tok

    api_client.cookies = {"access_token": access_tok}
    response = await api_client.get("/v1/auth/me")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["telegram_id"] == 200000003
    assert "id" in data


async def test_get_me_unauthenticated(api_client: AsyncClient) -> None:
    response = await api_client.get("/v1/auth/me")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_ban_unban_user(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, admin_perms = await _create_user_with_permissions(
        session,
        permission_slugs=["users.ban"],
        role_slug="admin_ban",
        public_key="b" * 64,
    )
    admin_cookies = _auth_cookies(admin.id, admin_perms)

    # Create target user via Telegram login
    auth_data = _make_telegram_auth_data(telegram_id=200000004)
    login_resp = await api_client.post("/v1/auth/telegram", json=auth_data)
    assert login_resp.status_code == status.HTTP_200_OK
    target_access = login_resp.cookies.get("access_token")
    assert target_access
    api_client.cookies = {"access_token": target_access}
    me_resp = await api_client.get("/v1/auth/me")
    target_id = me_resp.json()["id"]

    # Ban the target user
    api_client.cookies = admin_cookies
    ban_resp = await api_client.post(
        f"/v1/users/{target_id}/ban",
        json={"reason": "cheating"},
    )
    assert ban_resp.status_code == status.HTTP_200_OK
    assert ban_resp.json()["is_banned"] is True

    # Target should now be forbidden
    api_client.cookies = {"access_token": target_access}
    me_resp2 = await api_client.get("/v1/auth/me")
    assert me_resp2.status_code == status.HTTP_403_FORBIDDEN

    # Unban the target user
    api_client.cookies = admin_cookies
    unban_resp = await api_client.post(f"/v1/users/{target_id}/unban")
    assert unban_resp.status_code == status.HTTP_200_OK
    assert unban_resp.json()["is_banned"] is False


async def test_list_users_pagination(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, admin_perms = await _create_user_with_permissions(
        session,
        permission_slugs=["users.list"],
        role_slug="admin_list",
        public_key="c" * 64,
    )
    admin_cookies = _auth_cookies(admin.id, admin_perms)

    # Create a few users via Telegram login
    for i in range(3):
        auth_data = _make_telegram_auth_data(telegram_id=300000000 + i)
        resp = await api_client.post("/v1/auth/telegram", json=auth_data)
        assert resp.status_code == status.HTTP_200_OK

    # List users with pagination
    api_client.cookies = admin_cookies
    response = await api_client.get(
        "/v1/users",
        params={"limit": 2, "offset": 0},
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "items" in data
    assert "total" in data
    assert len(data["items"]) <= 2
    assert data["total"] >= 4  # admin + 3 created users
    assert data["has_more"] is True


async def test_list_users_no_permission(api_client: AsyncClient, session: AsyncSession) -> None:
    user, user_perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="noperm",
        public_key="d" * 64,
    )
    api_client.cookies = _auth_cookies(user.id, user_perms)

    response = await api_client.get("/v1/users")
    assert response.status_code == status.HTTP_403_FORBIDDEN


async def test_telegram_oauth_login_redirects(api_client: AsyncClient) -> None:
    response = await api_client.get("/v1/auth/telegram/login", follow_redirects=False)
    assert response.status_code == status.HTTP_302_FOUND
    location = response.headers.get("location", "")
    assert "oauth.telegram.org/auth" in location
    assert "oauth_state" in response.cookies
    assert "oauth_verifier" in response.cookies


async def test_telegram_oauth_login_with_token_sets_link_cookie(api_client: AsyncClient) -> None:
    """GET /login?token=JWT sets oauth_link_token cookie."""
    jwt_service = create_jwt_service()
    user_id = uuid.uuid4()
    token = jwt_service.create_access_token(user_id, [])

    response = await api_client.get(
        "/v1/auth/telegram/login",
        params={"token": token},
        follow_redirects=False,
    )
    assert response.status_code == status.HTTP_302_FOUND
    assert "oauth_link_token" in response.cookies


async def test_telegram_oauth_login_without_token_no_link_cookie(api_client: AsyncClient) -> None:
    """GET /login without token does NOT set oauth_link_token cookie."""
    response = await api_client.get("/v1/auth/telegram/login", follow_redirects=False)
    assert response.status_code == status.HTTP_302_FOUND
    assert "oauth_link_token" not in response.cookies


async def test_telegram_oauth_login_invalid_token_no_link_cookie(api_client: AsyncClient) -> None:
    """GET /login?token=invalid does NOT set oauth_link_token but still redirects."""
    response = await api_client.get(
        "/v1/auth/telegram/login",
        params={"token": "invalid-jwt-token"},
        follow_redirects=False,
    )
    assert response.status_code == status.HTTP_302_FOUND
    assert "oauth_link_token" not in response.cookies


async def test_telegram_oauth_callback_missing_state(api_client: AsyncClient) -> None:
    response = await api_client.get("/v1/auth/telegram/callback")
    assert response.status_code == status.HTTP_200_OK
    assert "Session expired" in response.text


async def test_telegram_oauth_callback_state_mismatch(api_client: AsyncClient) -> None:
    api_client.cookies = {"oauth_state": "saved-state", "oauth_verifier": "verifier"}
    response = await api_client.get(
        "/v1/auth/telegram/callback",
        params={"state": "wrong-state", "code": "test-code"},
    )
    assert response.status_code == status.HTTP_200_OK
    assert "CSRF" in response.text


async def test_list_roles(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, admin_perms = await _create_user_with_permissions(
        session,
        permission_slugs=["roles.list"],
        role_slug="admin_roles",
        public_key="e" * 64,
    )
    api_client.cookies = _auth_cookies(admin.id, admin_perms)

    response = await api_client.get("/v1/roles")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 1  # at least the player role


async def test_link_telegram_to_ton_account(api_client: AsyncClient) -> None:
    """Login via TON, then link Telegram with JWT → /me returns both fields."""
    fake_public_key = "a" * 64
    proof_data = {
        "address": "0:" + "0" * 64,
        "proof": {
            "domain": "example.com",
            "timestamp": int(time.time()),
            "payload": "test-payload",
            "signature": "AAAA",
            "state_init": "AAAA",
        },
    }
    with patch(
        "src.modules.auth.services.ton_proof_service.TonProofService.verify",
        return_value=fake_public_key,
    ):
        ton_resp = await api_client.post("/v1/auth/ton-proof", json=proof_data)
    assert ton_resp.status_code == status.HTTP_200_OK

    access_tok = ton_resp.cookies.get("access_token")
    assert access_tok

    # Now link Telegram with the existing JWT
    api_client.cookies = {"access_token": access_tok}
    tg_data = _make_telegram_auth_data(telegram_id=500000001)
    tg_resp = await api_client.post("/v1/auth/telegram", json=tg_data)
    assert tg_resp.status_code == status.HTTP_200_OK

    # Check /me returns both
    new_access = tg_resp.cookies.get("access_token") or access_tok
    api_client.cookies = {"access_token": new_access}
    me_resp = await api_client.get("/v1/auth/me")
    assert me_resp.status_code == status.HTTP_200_OK
    me_data = me_resp.json()
    assert me_data["public_key"] == fake_public_key
    assert me_data["telegram_id"] == 500000001


async def test_link_ton_to_telegram_account(api_client: AsyncClient) -> None:
    """Login via Telegram, then link TON with JWT → both fields present."""
    tg_data = _make_telegram_auth_data(telegram_id=500000002)
    tg_resp = await api_client.post("/v1/auth/telegram", json=tg_data)
    assert tg_resp.status_code == status.HTTP_200_OK

    access_tok = tg_resp.cookies.get("access_token")
    assert access_tok

    # Now link TON with the existing JWT
    fake_public_key = "f" * 64
    proof_data = {
        "address": "0:" + "1" * 64,
        "proof": {
            "domain": "example.com",
            "timestamp": int(time.time()),
            "payload": "test-payload",
            "signature": "AAAA",
            "state_init": "AAAA",
        },
    }
    api_client.cookies = {"access_token": access_tok}
    with patch(
        "src.modules.auth.services.ton_proof_service.TonProofService.verify",
        return_value=fake_public_key,
    ):
        ton_resp = await api_client.post("/v1/auth/ton-proof", json=proof_data)
    assert ton_resp.status_code == status.HTTP_200_OK

    # Check /me returns both
    new_access = ton_resp.cookies.get("access_token") or access_tok
    api_client.cookies = {"access_token": new_access}
    me_resp = await api_client.get("/v1/auth/me")
    assert me_resp.status_code == status.HTTP_200_OK
    me_data = me_resp.json()
    assert me_data["public_key"] == fake_public_key
    assert me_data["telegram_id"] == 500000002


async def test_link_conflict_different_user(api_client: AsyncClient) -> None:
    """Two users; trying to link the other's telegram_id → 409."""
    # Create user A via Telegram
    tg_data_a = _make_telegram_auth_data(telegram_id=500000003)
    resp_a = await api_client.post("/v1/auth/telegram", json=tg_data_a)
    assert resp_a.status_code == status.HTTP_200_OK

    # Create user B via TON
    fake_pk = "d" * 64
    proof_data = {
        "address": "0:" + "2" * 64,
        "proof": {
            "domain": "example.com",
            "timestamp": int(time.time()),
            "payload": "test-payload",
            "signature": "AAAA",
            "state_init": "AAAA",
        },
    }
    with patch(
        "src.modules.auth.services.ton_proof_service.TonProofService.verify",
        return_value=fake_pk,
    ):
        resp_b = await api_client.post("/v1/auth/ton-proof", json=proof_data)
    assert resp_b.status_code == status.HTTP_200_OK

    access_tok_b = resp_b.cookies.get("access_token")
    assert access_tok_b

    # User B tries to link user A's telegram_id → 409
    api_client.cookies = {"access_token": access_tok_b}
    tg_data_conflict = _make_telegram_auth_data(telegram_id=500000003)
    conflict_resp = await api_client.post("/v1/auth/telegram", json=tg_data_conflict)
    assert conflict_resp.status_code == status.HTTP_409_CONFLICT


def _make_mini_app_init_data(
    *,
    bot_token: str = _BOT_TOKEN,
    telegram_id: int = 123456789,
    first_name: str = "John",
    last_name: str | None = None,
    username: str | None = None,
) -> str:

    user_data: dict[str, object] = {"id": telegram_id, "first_name": first_name}
    if last_name is not None:
        user_data["last_name"] = last_name
    if username is not None:
        user_data["username"] = username

    auth_date = str(int(time.time()))
    params: dict[str, str] = {
        "user": json.dumps(user_data, separators=(",", ":")),
        "auth_date": auth_date,
    }

    check_items = sorted(f"{k}={v}" for k, v in params.items())
    data_check_string = "\n".join(check_items)
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    computed_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

    params["hash"] = computed_hash
    return urlencode(params)


async def test_telegram_mini_app_login_flow(api_client: AsyncClient) -> None:
    init_data = _make_mini_app_init_data(telegram_id=600000001, first_name="MiniApp", username="miniuser")
    response = await api_client.post("/v1/auth/telegram-mini-app", json={"init_data": init_data})
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert "access_token" in response.cookies
    assert "refresh_token" in response.cookies


async def test_link_mini_app_to_ton_account(api_client: AsyncClient) -> None:
    """Login via TON, then link Mini App identity → /me returns both fields."""
    fake_public_key = "a" * 64
    proof_data = {
        "address": "0:" + "3" * 64,
        "proof": {
            "domain": "example.com",
            "timestamp": int(time.time()),
            "payload": "test-payload",
            "signature": "AAAA",
            "state_init": "AAAA",
        },
    }
    with patch(
        "src.modules.auth.services.ton_proof_service.TonProofService.verify",
        return_value=fake_public_key,
    ):
        ton_resp = await api_client.post("/v1/auth/ton-proof", json=proof_data)
    assert ton_resp.status_code == status.HTTP_200_OK

    access_tok = ton_resp.cookies.get("access_token")
    assert access_tok

    # Link Mini App
    api_client.cookies = {"access_token": access_tok}
    init_data = _make_mini_app_init_data(telegram_id=600000002, first_name="Mini")
    mini_resp = await api_client.post("/v1/auth/telegram-mini-app", json={"init_data": init_data})
    assert mini_resp.status_code == status.HTTP_200_OK

    # Check /me returns both
    new_access = mini_resp.cookies.get("access_token") or access_tok
    api_client.cookies = {"access_token": new_access}
    me_resp = await api_client.get("/v1/auth/me")
    assert me_resp.status_code == status.HTTP_200_OK
    me_data = me_resp.json()
    assert me_data["public_key"] == fake_public_key
    assert me_data["telegram_id"] == 600000002
