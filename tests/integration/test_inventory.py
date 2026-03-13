import uuid
from typing import TYPE_CHECKING

import pytest
from fastapi import status

from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from src.modules.characters.models import PlayerCharacter
from src.modules.creature_species.constants import CreatureType
from src.modules.creature_species.models import CreatureSpecies
from src.modules.inventory.models import PlayerInventory
from src.modules.items.models import ItemTemplate
from src.modules.player_creatures.models import PlayerCreature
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
    assert user.public_key is not None
    char = PlayerCharacter(
        id=uuid.uuid4(),
        user_id=user.public_key,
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
        "base_buy_price": 300,
        "base_sell_price": 150,
        "effect_type": "heal_hp",
        "effect_value": 20,
        "is_tradeable": True,
    }
    defaults.update(overrides)
    item = ItemTemplate(**defaults)
    session.add(item)
    await session.flush()
    return item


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


async def _create_species(session: "AsyncSession", **overrides: object) -> CreatureSpecies:
    defaults: dict[str, object] = {
        "id": uuid.uuid4(),
        "slug": f"species-{uuid.uuid4().hex[:8]}",
        "name": "TestSpecies",
        "tokedex_number": 999,
        "base_hp": 45,
        "base_attack": 49,
        "base_defense": 49,
        "base_special_attack": 65,
        "base_special_defense": 65,
        "base_speed": 45,
        "base_experience_yield": 64,
        "primary_type": CreatureType.GRASS,
    }
    defaults.update(overrides)
    species = CreatureSpecies(**defaults)
    session.add(species)
    await session.flush()
    return species


async def _create_creature(
    session: "AsyncSession",
    owner_character_id: uuid.UUID,
    species_id: uuid.UUID,
    current_hp: int = 20,
    max_hp: int = 20,
) -> PlayerCreature:
    creature = PlayerCreature(
        id=uuid.uuid4(),
        owner_character_id=owner_character_id,
        species_id=species_id,
        level=5,
        experience=0,
        nature="hardy",
        iv_hp=15,
        iv_attack=15,
        iv_defense=15,
        iv_special_attack=15,
        iv_special_defense=15,
        iv_speed=15,
        current_hp=current_hp,
        max_hp=max_hp,
        attack=12,
        defense=12,
        special_attack=14,
        special_defense=14,
        speed=12,
    )
    session.add(creature)
    await session.flush()
    return creature


@pytest.fixture(autouse=True)
async def _seed_player_role(session: "AsyncSession") -> None:
    role = Role(id=uuid.uuid4(), slug="player", name="Player")
    session.add(role)
    await session.flush()


# ── List ────────────────────────────────────────────────


async def test_list_empty_inventory(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="inv_empty", public_key="inv1" * 16
    )
    await _create_character(session, user)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.get("/v1/inventory")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 0
    assert data["items"] == []


async def test_list_with_items(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="inv_list", public_key="inv2" * 16
    )
    char = await _create_character(session, user)
    item = await _create_item_template(session)
    await _add_inventory(session, char.id, item.id, quantity=3)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.get("/v1/inventory")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["quantity"] == 3
    assert data["items"][0]["item_template"]["slug"] == item.slug


# ── Get specific item ────────────────────────────────────


async def test_get_specific_item(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="inv_get", public_key="inv3" * 16
    )
    char = await _create_character(session, user)
    item = await _create_item_template(session)
    await _add_inventory(session, char.id, item.id, quantity=5)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.get(f"/v1/inventory/{item.id}")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["quantity"] == 5


async def test_get_item_not_found(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="inv_notfound", public_key="inv4" * 16
    )
    await _create_character(session, user)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.get(f"/v1/inventory/{uuid.uuid4()}")
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Use item ─────────────────────────────────────────────


async def test_use_item_heal(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="inv_use", public_key="inv5" * 16
    )
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char.id, species.id, current_hp=10, max_hp=20)
    item = await _create_item_template(session, effect_type="heal_hp", effect_value=20)
    await _add_inventory(session, char.id, item.id, quantity=3)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.post(
        "/v1/inventory/use",
        json={
            "item_template_id": str(item.id),
            "target_creature_id": str(creature.id),
        },
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["remaining_quantity"] == 2
    assert data["effect_type"] == "heal_hp"
    assert "Healed" in data["message"]


async def test_use_last_item_removes_slot(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session, permission_slugs=[], role_slug="inv_last", public_key="inv6" * 16
    )
    char = await _create_character(session, user)
    species = await _create_species(session, tokedex_number=998)
    creature = await _create_creature(session, char.id, species.id, current_hp=5, max_hp=20)
    item = await _create_item_template(
        session, slug=f"last-{uuid.uuid4().hex[:6]}", effect_type="heal_hp", effect_value=20
    )
    item_id = item.id
    creature_id = creature.id
    await _add_inventory(session, char.id, item_id, quantity=1)
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.post(
        "/v1/inventory/use",
        json={
            "item_template_id": str(item_id),
            "target_creature_id": str(creature_id),
        },
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["remaining_quantity"] == 0

    # Verify item no longer in inventory
    get_resp = await api_client.get(f"/v1/inventory/{item_id}")
    assert get_resp.status_code == status.HTTP_404_NOT_FOUND


# ── Auth ─────────────────────────────────────────────────


async def test_unauthorized(api_client: "AsyncClient") -> None:
    api_client.cookies = {}
    response = await api_client.get("/v1/inventory")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
