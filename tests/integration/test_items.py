import uuid
from typing import TYPE_CHECKING

import pytest
from fastapi import status

from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from tests.factories.items import build_item_payload
from tests.integration.conftest import create_jwt_service

if TYPE_CHECKING:
    from httpx import AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession


async def _create_user_with_permissions(
    session: AsyncSession,
    *,
    permission_slugs: list[str],
    role_slug: str = "admin",
    public_key: str | None = None,
) -> tuple[User, list[str]]:
    user = User(
        id=uuid.uuid4(),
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


async def test_list_items_public(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["items.create"],
        role_slug="items_list_admin",
        public_key="i1" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    await api_client.post("/v1/items", json=build_item_payload(slug="potion-list"))

    api_client.cookies = {}
    response = await api_client.get("/v1/items", params={"limit": 10, "offset": 0})
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "items" in data
    assert "total" in data
    assert data["total"] >= 1


async def test_get_item_public(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["items.create"],
        role_slug="items_get_admin",
        public_key="i2" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    create_resp = await api_client.post("/v1/items", json=build_item_payload(slug="potion-get"))
    item_id = create_resp.json()["id"]

    api_client.cookies = {}
    response = await api_client.get(f"/v1/items/{item_id}")
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["slug"] == "potion-get"


async def test_get_item_by_slug_public(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["items.create"],
        role_slug="items_slug_admin",
        public_key="i3" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    await api_client.post("/v1/items", json=build_item_payload(slug="potion-slug"))

    api_client.cookies = {}
    response = await api_client.get("/v1/items/slug/potion-slug")
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["slug"] == "potion-slug"


async def test_create_item_admin(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["items.create"],
        role_slug="items_create_admin",
        public_key="i4" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    response = await api_client.post("/v1/items", json=build_item_payload())
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["slug"] == "potion"
    assert data["name"] == "Potion"
    assert data["item_type"] == "consumable"
    assert "id" in data


async def test_create_item_unauthorized(api_client: AsyncClient) -> None:
    api_client.cookies = {}
    response = await api_client.post("/v1/items", json=build_item_payload())
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_create_item_forbidden(api_client: AsyncClient, session: AsyncSession) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="noperm_items",
        public_key="i5" * 32,
    )
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.post("/v1/items", json=build_item_payload())
    assert response.status_code == status.HTTP_403_FORBIDDEN


async def test_update_item_admin(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["items.create", "items.update"],
        role_slug="items_update_admin",
        public_key="i6" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    create_resp = await api_client.post("/v1/items", json=build_item_payload(slug="potion-upd"))
    item_id = create_resp.json()["id"]

    response = await api_client.patch(
        f"/v1/items/{item_id}",
        json={"name": "Super Potion", "base_buy_price": 700},
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["name"] == "Super Potion"
    assert response.json()["base_buy_price"] == 700


async def test_delete_item_admin(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["items.create", "items.delete"],
        role_slug="items_delete_admin",
        public_key="i7" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    create_resp = await api_client.post("/v1/items", json=build_item_payload(slug="potion-del"))
    item_id = create_resp.json()["id"]

    response = await api_client.delete(f"/v1/items/{item_id}")
    assert response.status_code == status.HTTP_204_NO_CONTENT

    api_client.cookies = {}
    get_resp = await api_client.get(f"/v1/items/{item_id}")
    assert get_resp.status_code == status.HTTP_404_NOT_FOUND


async def test_list_items_pagination(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["items.create"],
        role_slug="items_page_admin",
        public_key="i8" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    for i in range(3):
        await api_client.post("/v1/items", json=build_item_payload(slug=f"item-page-{i}"))

    api_client.cookies = {}
    response = await api_client.get("/v1/items", params={"limit": 2, "offset": 0})
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert len(data["items"]) == 2
    assert data["total"] == 3
    assert data["has_more"] is True

    response2 = await api_client.get("/v1/items", params={"limit": 2, "offset": 2})
    data2 = response2.json()
    assert len(data2["items"]) == 1
    assert data2["has_more"] is False
