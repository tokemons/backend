import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
from fastapi import status

from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from src.modules.characters.models import PlayerCharacter
from src.modules.currency.models import CurrencyAccount
from src.modules.economy.models import AuctionListing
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


async def _add_inventory(
    session: "AsyncSession",
    character_id: uuid.UUID,
    item_template_id: uuid.UUID,
    quantity: int = 5,
) -> PlayerInventory:
    inv = PlayerInventory(
        id=uuid.uuid4(),
        character_id=character_id,
        item_template_id=item_template_id,
        quantity=quantity,
    )
    session.add(inv)
    await session.flush()
    return inv


async def _create_listing(
    session: "AsyncSession",
    seller_character_id: uuid.UUID,
    item_template_id: uuid.UUID,
    **overrides: object,
) -> AuctionListing:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "seller_character_id": seller_character_id,
        "item_template_id": item_template_id,
        "quantity": 1,
        "item_name": "Potion",
        "starting_price": 100,
        "buyout_price": 500,
        "current_bid": 0,
        "bid_increment": 10,
        "duration_hours": 24,
        "end_time": datetime.now(UTC) + timedelta(hours=24),
        "status": "active",
    }
    defaults.update(overrides)
    listing = AuctionListing(**defaults)
    session.add(listing)
    await session.flush()
    return listing


@pytest.fixture(autouse=True)
async def _seed_player_role(session: "AsyncSession") -> None:
    role = Role(id=uuid.uuid4(), slug="player", name="Player")
    session.add(role)
    await session.flush()


# ── List / Detail ─────────────────────────────────────


async def test_list_active_listings(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, _perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="auc_list", public_key="aucl" * 16
    )
    char = await _create_character(session, user)
    item = await _create_item_template(session)
    await _create_listing(session, char.id, item.id)

    response = await api_client.get("/v1/economy/auction/listings")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] >= 1


async def test_get_listing_detail(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, _perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="auc_det", public_key="aucd" * 16
    )
    char = await _create_character(session, user)
    item = await _create_item_template(session)
    listing = await _create_listing(session, char.id, item.id)

    response = await api_client.get(f"/v1/economy/auction/listings/{listing.id}")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["starting_price"] == 100


# ── Create listing via API ────────────────────────────


async def test_create_listing_via_api(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="auc_create", public_key="aucc" * 16
    )
    char = await _create_character(session, user)
    item = await _create_item_template(session, is_tradeable=True)
    await _add_inventory(session, char.id, item.id, quantity=3)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.post(
        "/v1/economy/auction/listings",
        json={
            "item_template_id": str(item.id),
            "quantity": 1,
            "starting_price": 100,
            "buyout_price": 500,
            "duration_hours": 24,
        },
    )
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["item_name"] == "Potion"
    assert data["starting_price"] == 100


# ── Bid flow ──────────────────────────────────────────


async def test_bid_flow(api_client: "AsyncClient", session: "AsyncSession") -> None:
    seller_user, _ = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="auc_sell", public_key="aucS" * 16
    )
    seller_char = await _create_character(session, seller_user)
    item = await _create_item_template(session)
    listing = await _create_listing(session, seller_char.id, item.id, starting_price=100, bid_increment=10)

    bidder_user, bidder_perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="auc_bid", public_key="aucB" * 16
    )
    bidder_char = await _create_character(session, bidder_user)
    await _give_gold(session, bidder_char.id, 5000)
    api_client.cookies = _auth_cookies(bidder_user.id, bidder_perms)

    response = await api_client.post(
        f"/v1/economy/auction/listings/{listing.id}/bid",
        json={"amount": 100},
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["amount"] == 100
    assert data["is_winning"] is True


# ── Buyout flow ───────────────────────────────────────


async def test_buyout_flow(api_client: "AsyncClient", session: "AsyncSession") -> None:
    seller_user, _ = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="auc_sell_bo", public_key="buyo" * 16
    )
    seller_char = await _create_character(session, seller_user)
    item = await _create_item_template(session)
    listing = await _create_listing(session, seller_char.id, item.id, buyout_price=500)

    buyer_user, buyer_perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="auc_buy_bo", public_key="buyB" * 16
    )
    buyer_char = await _create_character(session, buyer_user)
    await _give_gold(session, buyer_char.id, 5000)
    api_client.cookies = _auth_cookies(buyer_user.id, buyer_perms)

    response = await api_client.post(f"/v1/economy/auction/listings/{listing.id}/buyout")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["status"] == "completed"


# ── Cancel ────────────────────────────────────────────


async def test_cancel_listing(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="auc_cancel", public_key="canc" * 16
    )
    char = await _create_character(session, user)
    item = await _create_item_template(session, is_tradeable=True)
    await _add_inventory(session, char.id, item.id, quantity=3)
    api_client.cookies = _auth_cookies(user.id, perms)

    # Create via API
    create_resp = await api_client.post(
        "/v1/economy/auction/listings",
        json={
            "item_template_id": str(item.id),
            "quantity": 1,
            "starting_price": 100,
            "duration_hours": 24,
        },
    )
    listing_id = create_resp.json()["id"]

    # Cancel
    response = await api_client.delete(f"/v1/economy/auction/listings/{listing_id}")
    assert response.status_code == status.HTTP_204_NO_CONTENT


# ── My listings / My bids ────────────────────────────


async def test_get_my_listings_empty(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="auc_my_empty", public_key="mye0" * 16
    )
    await _create_character(session, user)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.get("/v1/economy/auction/my/listings")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 0
    assert data["items"] == []


async def test_get_my_listings_with_listing(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="auc_my_list", public_key="myls" * 16
    )
    char = await _create_character(session, user)
    item = await _create_item_template(session)
    await _create_listing(session, char.id, item.id)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.get("/v1/economy/auction/my/listings")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1


async def test_get_my_bids_empty(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="auc_my_bids_e", public_key="myb0" * 16
    )
    await _create_character(session, user)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.get("/v1/economy/auction/my/bids")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 0
    assert data["items"] == []


async def test_get_my_bids_with_bid(api_client: "AsyncClient", session: "AsyncSession") -> None:
    # Create seller with listing
    seller_user, _ = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="auc_sell_mb", public_key="smb1" * 16
    )
    seller_char = await _create_character(session, seller_user)
    item = await _create_item_template(session)
    listing = await _create_listing(session, seller_char.id, item.id, starting_price=100, bid_increment=10)
    listing_id = listing.id  # capture before API calls may invalidate ORM state

    # Create bidder with gold, place a bid via API
    bidder_user, bidder_perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="auc_bid_mb", public_key="bmb1" * 16
    )
    bidder_char = await _create_character(session, bidder_user)
    await _give_gold(session, bidder_char.id, 5000)
    api_client.cookies = _auth_cookies(bidder_user.id, bidder_perms)

    # Place a bid
    bid_resp = await api_client.post(
        f"/v1/economy/auction/listings/{listing_id}/bid",
        json={"amount": 100},
    )
    assert bid_resp.status_code == status.HTTP_200_OK

    # Now get my bids
    response = await api_client.get("/v1/economy/auction/my/bids")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["listing_id"] == str(listing_id)


async def test_get_my_listings_unauthorized(api_client: "AsyncClient") -> None:
    api_client.cookies = {}
    response = await api_client.get("/v1/economy/auction/my/listings")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_get_my_bids_unauthorized(api_client: "AsyncClient") -> None:
    api_client.cookies = {}
    response = await api_client.get("/v1/economy/auction/my/bids")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


# ── Admin settle ──────────────────────────────────────


async def test_admin_settle(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["economy.settle"],
        role_slug="auc_admin",
        public_key="adms" * 16,
    )
    char = await _create_character(session, user)

    item = await _create_item_template(session)
    # Create an expired listing with no bids
    await _create_listing(
        session,
        char.id,
        item.id,
        end_time=datetime.now(UTC) - timedelta(hours=1),
    )

    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.post("/v1/economy/auction/admin/settle")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["settled_count"] >= 1
