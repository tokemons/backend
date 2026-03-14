import uuid
from typing import TYPE_CHECKING

import pytest
from fastapi import status

from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from src.modules.characters.models import PlayerCharacter
from src.modules.currency.models import CurrencyAccount
from src.modules.economy.models import Shop, ShopItem
from src.modules.inventory.models import PlayerInventory
from src.modules.items.models import ItemTemplate
from tests.integration.conftest import create_jwt_service

if TYPE_CHECKING:
    from httpx import AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession


async def _create_user_with_permissions(
    session: "AsyncSession",
    *,
    permission_slugs: list[str],
    role_slug: str = "admin",
    public_key: str | None = None,
) -> tuple[User, list[str]]:
    user = User(id=uuid.uuid4(), public_key=public_key, wallet_addresses=[])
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


async def _create_character(session: "AsyncSession", user: User) -> PlayerCharacter:
    char = PlayerCharacter(
        id=uuid.uuid4(),
        user_id=user.id,
        display_name=f"hero-{uuid.uuid4().hex[:8]}",
    )
    session.add(char)
    await session.flush()
    return char


async def _create_item_template(session: "AsyncSession", **overrides: object) -> ItemTemplate:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "slug": f"item-{uuid.uuid4().hex[:8]}",
        "name": "Potion",
        "description": "Restores 20 HP",
        "item_type": "consumable",
        "stackable": True,
        "max_stack": 99,
        "base_buy_price": 100,
        "base_sell_price": 50,
        "effect_type": "heal_hp",
        "effect_value": 20,
        "is_tradeable": True,
    }
    defaults.update(overrides)
    item = ItemTemplate(**defaults)
    session.add(item)
    await session.flush()
    return item


async def _create_shop(session: "AsyncSession", **overrides: object) -> Shop:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "slug": f"shop-{uuid.uuid4().hex[:8]}",
        "name": "General Store",
    }
    defaults.update(overrides)
    shop = Shop(**defaults)
    session.add(shop)
    await session.flush()
    return shop


async def _add_shop_item(
    session: "AsyncSession",
    shop_id: uuid.UUID,
    item_template_id: uuid.UUID,
    **overrides: object,
) -> ShopItem:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "shop_id": shop_id,
        "item_template_id": item_template_id,
    }
    defaults.update(overrides)
    si = ShopItem(**defaults)
    session.add(si)
    await session.flush()
    return si


async def _give_gold(
    session: "AsyncSession",
    character_id: uuid.UUID,
    amount: int = 10000,
) -> None:
    account = CurrencyAccount(
        id=uuid.uuid4(),
        owner_character_id=character_id,
        currency_code="GOLD",
        balance=amount,
    )
    session.add(account)
    await session.flush()


@pytest.fixture(autouse=True)
async def _seed_player_role(session: "AsyncSession") -> None:
    role = Role(id=uuid.uuid4(), slug="player", name="Player")
    session.add(role)
    await session.flush()


# ── List / Detail ─────────────────────────────────────


async def test_list_shops(api_client: "AsyncClient", session: "AsyncSession") -> None:
    await _create_shop(session, slug="shop-list-1", name="Store 1")
    await _create_shop(session, slug="shop-list-2", name="Store 2")

    response = await api_client.get("/v1/economy/shops")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] >= 2


async def test_get_shop_detail(api_client: "AsyncClient", session: "AsyncSession") -> None:
    shop = await _create_shop(session, slug="shop-detail")
    item = await _create_item_template(session)
    await _add_shop_item(session, shop.id, item.id)

    response = await api_client.get("/v1/economy/shops/shop-detail")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["slug"] == "shop-detail"
    assert len(data["items"]) == 1


# ── Buy / Sell ────────────────────────────────────────


async def test_buy_item(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="shop_buyer", public_key="buy1" * 16
    )
    char = await _create_character(session, user)
    await _give_gold(session, char.id, 10000)

    item = await _create_item_template(session, base_buy_price=100)
    shop = await _create_shop(session, slug="buy-shop")
    await _add_shop_item(session, shop.id, item.id)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.post(
        "/v1/economy/shops/buy-shop/buy",
        json={"item_template_id": str(item.id), "quantity": 2},
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total_price"] == 200
    assert data["quantity"] == 2


async def test_sell_item(api_client: "AsyncClient", session: "AsyncSession") -> None:

    user, perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="shop_seller", public_key="sell" * 16
    )
    char = await _create_character(session, user)
    await _give_gold(session, char.id, 0)

    item = await _create_item_template(session, base_sell_price=50, is_tradeable=True)
    await _create_shop(session, slug="sell-shop")

    inv = PlayerInventory(
        id=uuid.uuid4(),
        character_id=char.id,
        item_template_id=item.id,
        quantity=5,
    )
    session.add(inv)
    await session.flush()

    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.post(
        "/v1/economy/shops/sell-shop/sell",
        json={"item_template_id": str(item.id), "quantity": 3},
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total_price"] == 150


# ── Admin CRUD ────────────────────────────────────────


async def test_admin_create_shop(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["economy.create"],
        role_slug="shop_admin_c",
        public_key="admc" * 16,
    )
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.post(
        "/v1/economy/shops",
        json={"slug": "new-shop", "name": "New Shop"},
    )
    assert response.status_code == status.HTTP_201_CREATED
    assert response.json()["slug"] == "new-shop"


async def test_admin_delete_shop(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["economy.delete"],
        role_slug="shop_admin_d",
        public_key="admd" * 16,
    )
    shop = await _create_shop(session, slug="delete-me")
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.delete(f"/v1/economy/shops/{shop.id}")
    assert response.status_code == status.HTTP_204_NO_CONTENT


async def test_admin_add_item(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["economy.create"],
        role_slug="shop_admin_ai",
        public_key="adai" * 16,
    )
    shop = await _create_shop(session, slug="item-add-shop")
    item = await _create_item_template(session)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.post(
        f"/v1/economy/shops/{shop.id}/items",
        json={"item_template_id": str(item.id)},
    )
    assert response.status_code == status.HTTP_201_CREATED


async def test_admin_update_shop(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["economy.update"],
        role_slug="shop_admin_u",
        public_key="admu" * 16,
    )
    shop = await _create_shop(session, slug="update-me", name="Old Name")
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.patch(
        f"/v1/economy/shops/{shop.id}",
        json={"name": "New Name"},
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["name"] == "New Name"
    assert data["slug"] == "update-me"


async def test_admin_update_shop_forbidden(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="no_upd_perms",
        public_key="noup" * 16,
    )
    shop = await _create_shop(session, slug="no-update")
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.patch(
        f"/v1/economy/shops/{shop.id}",
        json={"name": "Should Fail"},
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN


async def test_admin_remove_shop_item(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["economy.delete"],
        role_slug="shop_admin_ri",
        public_key="adri" * 16,
    )
    shop = await _create_shop(session, slug="remove-item-shop")
    item = await _create_item_template(session)
    shop_item = await _add_shop_item(session, shop.id, item.id)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.delete(
        f"/v1/economy/shops/{shop.id}/items/{shop_item.id}",
    )
    assert response.status_code == status.HTTP_204_NO_CONTENT


async def test_admin_remove_shop_item_forbidden(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="no_del_item_perms",
        public_key="nodi" * 16,
    )
    shop = await _create_shop(session, slug="no-remove-item-shop")
    item = await _create_item_template(session)
    shop_item = await _add_shop_item(session, shop.id, item.id)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.delete(
        f"/v1/economy/shops/{shop.id}/items/{shop_item.id}",
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN


# ── Auth ──────────────────────────────────────────────


async def test_buy_unauthorized(api_client: "AsyncClient", session: "AsyncSession") -> None:
    shop = await _create_shop(session, slug="unauth-shop")
    api_client.cookies = {}

    response = await api_client.post(
        f"/v1/economy/shops/{shop.slug}/buy",
        json={"item_template_id": str(uuid.uuid4()), "quantity": 1},
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_admin_forbidden(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="no_perms",
        public_key="nope" * 16,
    )
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.post(
        "/v1/economy/shops",
        json={"slug": "forbidden", "name": "Forbidden"},
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN
