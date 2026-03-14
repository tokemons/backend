import uuid
from typing import TYPE_CHECKING

import pytest
from fastapi import status

from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from tests.factories.species import build_species_payload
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


async def test_create_species_admin(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["species.create"],
        role_slug="species_admin",
        public_key="a" * 64,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    response = await api_client.post(
        "/v1/creatures/species",
        json=build_species_payload(),
    )
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["slug"] == "bulbasaur"
    assert data["name"] == "Bulbasaur"
    assert data["tokedex_number"] == 1
    assert data["primary_type"] == "grass"
    assert "id" in data


async def test_create_species_duplicate_slug(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["species.create"],
        role_slug="species_admin_dup",
        public_key="b" * 64,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    await api_client.post("/v1/creatures/species", json=build_species_payload(slug="charmander", tokedex_number=4))
    response = await api_client.post(
        "/v1/creatures/species",
        json=build_species_payload(slug="charmander", tokedex_number=5),
    )
    assert response.status_code == status.HTTP_409_CONFLICT


async def test_create_species_duplicate_tokedex_number(
    api_client: AsyncClient,
    session: AsyncSession,
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["species.create"],
        role_slug="species_admin_dup_num",
        public_key="b1" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    await api_client.post(
        "/v1/creatures/species",
        json=build_species_payload(slug="charmander-dup", tokedex_number=4),
    )
    response = await api_client.post(
        "/v1/creatures/species",
        json=build_species_payload(slug="squirtle-dup", tokedex_number=4),
    )
    assert response.status_code == status.HTTP_409_CONFLICT


async def test_create_species_no_auth(api_client: AsyncClient) -> None:
    api_client.cookies = {}
    response = await api_client.post(
        "/v1/creatures/species",
        json=build_species_payload(),
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_create_species_no_permission(api_client: AsyncClient, session: AsyncSession) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="noperm_species",
        public_key="c" * 64,
    )
    api_client.cookies = _auth_cookies(user.id, perms)

    response = await api_client.post(
        "/v1/creatures/species",
        json=build_species_payload(),
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN


async def test_list_species_public(api_client: AsyncClient, session: AsyncSession) -> None:
    # Create a species first
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["species.create"],
        role_slug="species_list_admin",
        public_key="d" * 64,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    await api_client.post(
        "/v1/creatures/species",
        json=build_species_payload(slug="squirtle", tokedex_number=7),
    )

    # List without auth
    api_client.cookies = {}
    response = await api_client.get("/v1/creatures/species", params={"limit": 10, "offset": 0})
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "items" in data
    assert "total" in data
    assert data["total"] >= 1


async def test_get_species_by_id(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["species.create"],
        role_slug="species_get_admin",
        public_key="e" * 64,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    create_resp = await api_client.post(
        "/v1/creatures/species",
        json=build_species_payload(slug="pikachu", tokedex_number=25),
    )
    species_id = create_resp.json()["id"]

    # Get by ID without auth
    api_client.cookies = {}
    response = await api_client.get(f"/v1/creatures/species/{species_id}")
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["slug"] == "pikachu"


async def test_get_species_by_slug(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["species.create"],
        role_slug="species_slug_admin",
        public_key="f" * 64,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    await api_client.post(
        "/v1/creatures/species",
        json=build_species_payload(slug="eevee", tokedex_number=133),
    )

    api_client.cookies = {}
    response = await api_client.get("/v1/creatures/species/slug/eevee")
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["slug"] == "eevee"


async def test_update_species_admin(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["species.create", "species.update"],
        role_slug="species_update_admin",
        public_key="aa" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    create_resp = await api_client.post(
        "/v1/creatures/species",
        json=build_species_payload(slug="mewtwo", tokedex_number=150),
    )
    species_id = create_resp.json()["id"]

    response = await api_client.patch(
        f"/v1/creatures/species/{species_id}",
        json={"name": "Mewtwo Updated", "base_hp": 106},
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["name"] == "Mewtwo Updated"
    assert response.json()["base_hp"] == 106


async def test_delete_species_admin(api_client: AsyncClient, session: AsyncSession) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["species.create", "species.delete"],
        role_slug="species_delete_admin",
        public_key="bb" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    create_resp = await api_client.post(
        "/v1/creatures/species",
        json=build_species_payload(slug="mew", tokedex_number=151),
    )
    species_id = create_resp.json()["id"]

    response = await api_client.delete(f"/v1/creatures/species/{species_id}")
    assert response.status_code == status.HTTP_204_NO_CONTENT

    # Verify it's gone
    api_client.cookies = {}
    get_resp = await api_client.get(f"/v1/creatures/species/{species_id}")
    assert get_resp.status_code == status.HTTP_404_NOT_FOUND


# ── Abilities CRUD ──────────────────────────────────────


async def _create_ability_via_api(
    api_client: AsyncClient,
    session: AsyncSession,
    *,
    slug: str = "overgrow",
    name: str = "Overgrow",
) -> dict[str, str]:
    """Helper: create an admin user and an ability, return the ability JSON."""
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["abilities.create", "abilities.update", "abilities.delete"],
        role_slug=f"ability_admin_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    payload = {
        "slug": slug,
        "name": name,
        "description": "Powers up Grass-type moves when HP is low.",
        "effect_type": "low_hp_type_boost",
        "effect_value": 50,
    }
    resp = await api_client.post("/v1/abilities", json=payload)
    assert resp.status_code == status.HTTP_201_CREATED
    result: dict[str, str] = resp.json()
    return result


async def test_create_ability(api_client: AsyncClient, session: AsyncSession) -> None:
    data = await _create_ability_via_api(api_client, session, slug="blaze", name="Blaze")
    assert data["slug"] == "blaze"
    assert data["name"] == "Blaze"
    assert data["effect_type"] == "low_hp_type_boost"
    assert "id" in data


async def test_list_abilities_public(api_client: AsyncClient, session: AsyncSession) -> None:
    await _create_ability_via_api(api_client, session, slug="torrent", name="Torrent")
    api_client.cookies = {}
    resp = await api_client.get("/v1/abilities", params={"limit": 10, "offset": 0})
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert "items" in data
    assert "total" in data
    assert data["total"] >= 1


async def test_get_ability_by_id(api_client: AsyncClient, session: AsyncSession) -> None:
    created = await _create_ability_via_api(api_client, session, slug="swarm", name="Swarm")
    ability_id = created["id"]
    api_client.cookies = {}
    resp = await api_client.get(f"/v1/abilities/{ability_id}")
    assert resp.status_code == status.HTTP_200_OK
    assert resp.json()["slug"] == "swarm"


async def test_get_ability_by_slug(api_client: AsyncClient, session: AsyncSession) -> None:
    await _create_ability_via_api(api_client, session, slug="intimidate", name="Intimidate")
    api_client.cookies = {}
    resp = await api_client.get("/v1/abilities/slug/intimidate")
    assert resp.status_code == status.HTTP_200_OK
    assert resp.json()["slug"] == "intimidate"


async def test_get_ability_not_found(api_client: AsyncClient) -> None:
    api_client.cookies = {}
    resp = await api_client.get(f"/v1/abilities/{uuid.uuid4()}")
    assert resp.status_code == status.HTTP_404_NOT_FOUND


async def test_update_ability(api_client: AsyncClient, session: AsyncSession) -> None:
    created = await _create_ability_via_api(api_client, session, slug="chlorophyll", name="Chlorophyll")
    ability_id = created["id"]
    # api_client.cookies already set by helper
    resp = await api_client.patch(
        f"/v1/abilities/{ability_id}",
        json={"name": "Chlorophyll Updated", "effect_value": 99},
    )
    assert resp.status_code == status.HTTP_200_OK
    assert resp.json()["name"] == "Chlorophyll Updated"
    assert resp.json()["effect_value"] == 99


async def test_delete_ability(api_client: AsyncClient, session: AsyncSession) -> None:
    created = await _create_ability_via_api(api_client, session, slug="static", name="Static")
    ability_id = created["id"]
    resp = await api_client.delete(f"/v1/abilities/{ability_id}")
    assert resp.status_code == status.HTTP_204_NO_CONTENT

    api_client.cookies = {}
    get_resp = await api_client.get(f"/v1/abilities/{ability_id}")
    assert get_resp.status_code == status.HTTP_404_NOT_FOUND


async def test_create_ability_duplicate_slug(api_client: AsyncClient, session: AsyncSession) -> None:
    await _create_ability_via_api(api_client, session, slug="levitate", name="Levitate")
    # cookies still set
    payload = {
        "slug": "levitate",
        "name": "Levitate2",
        "description": "Dup",
        "effect_type": "type_immunity",
        "effect_value": 0,
    }
    resp = await api_client.post("/v1/abilities", json=payload)
    assert resp.status_code == status.HTTP_409_CONFLICT


async def test_create_ability_no_auth(api_client: AsyncClient) -> None:
    api_client.cookies = {}
    payload = {
        "slug": "noauth",
        "name": "NoAuth",
        "description": "Test",
        "effect_type": "stat_boost",
        "effect_value": 10,
    }
    resp = await api_client.post("/v1/abilities", json=payload)
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


async def test_create_ability_no_permission(api_client: AsyncClient, session: AsyncSession) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"noperm_ability_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    api_client.cookies = _auth_cookies(user.id, perms)
    payload = {
        "slug": "noperm",
        "name": "NoPerm",
        "description": "Test",
        "effect_type": "stat_boost",
        "effect_value": 10,
    }
    resp = await api_client.post("/v1/abilities", json=payload)
    assert resp.status_code == status.HTTP_403_FORBIDDEN


# ── Moves CRUD ──────────────────────────────────────────


async def _create_move_via_api(
    api_client: AsyncClient,
    session: AsyncSession,
    *,
    slug: str = "thunderbolt",
    name: str = "Thunderbolt",
) -> dict[str, str]:
    """Helper: create an admin user and a move, return the move JSON."""
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["moves.create", "moves.update", "moves.delete"],
        role_slug=f"move_admin_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    payload = {
        "slug": slug,
        "name": name,
        "description": "A strong electric attack.",
        "move_type": "electric",
        "category": "special",
        "power": 90,
        "accuracy": 100,
        "pp": 15,
    }
    resp = await api_client.post("/v1/moves", json=payload)
    assert resp.status_code == status.HTTP_201_CREATED
    result: dict[str, str] = resp.json()
    return result


async def test_create_move(api_client: AsyncClient, session: AsyncSession) -> None:
    data = await _create_move_via_api(api_client, session, slug="flamethrower", name="Flamethrower")
    assert data["slug"] == "flamethrower"
    assert data["name"] == "Flamethrower"
    assert data["move_type"] == "electric"
    assert "id" in data


async def test_list_moves_public(api_client: AsyncClient, session: AsyncSession) -> None:
    await _create_move_via_api(api_client, session, slug="surf", name="Surf")
    api_client.cookies = {}
    resp = await api_client.get("/v1/moves", params={"limit": 10, "offset": 0})
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert "items" in data
    assert data["total"] >= 1


async def test_get_move_by_id(api_client: AsyncClient, session: AsyncSession) -> None:
    created = await _create_move_via_api(api_client, session, slug="ice-beam", name="Ice Beam")
    move_id = created["id"]
    api_client.cookies = {}
    resp = await api_client.get(f"/v1/moves/{move_id}")
    assert resp.status_code == status.HTTP_200_OK
    assert resp.json()["slug"] == "ice-beam"


async def test_get_move_by_slug(api_client: AsyncClient, session: AsyncSession) -> None:
    await _create_move_via_api(api_client, session, slug="earthquake", name="Earthquake")
    api_client.cookies = {}
    resp = await api_client.get("/v1/moves/slug/earthquake")
    assert resp.status_code == status.HTTP_200_OK
    assert resp.json()["slug"] == "earthquake"


async def test_get_move_not_found(api_client: AsyncClient) -> None:
    api_client.cookies = {}
    resp = await api_client.get(f"/v1/moves/{uuid.uuid4()}")
    assert resp.status_code == status.HTTP_404_NOT_FOUND


async def test_update_move(api_client: AsyncClient, session: AsyncSession) -> None:
    created = await _create_move_via_api(api_client, session, slug="psychic", name="Psychic")
    move_id = created["id"]
    resp = await api_client.patch(
        f"/v1/moves/{move_id}",
        json={"name": "Psychic Updated", "power": 95},
    )
    assert resp.status_code == status.HTTP_200_OK
    assert resp.json()["name"] == "Psychic Updated"
    assert resp.json()["power"] == 95


async def test_delete_move(api_client: AsyncClient, session: AsyncSession) -> None:
    created = await _create_move_via_api(api_client, session, slug="shadow-ball", name="Shadow Ball")
    move_id = created["id"]
    resp = await api_client.delete(f"/v1/moves/{move_id}")
    assert resp.status_code == status.HTTP_204_NO_CONTENT

    api_client.cookies = {}
    get_resp = await api_client.get(f"/v1/moves/{move_id}")
    assert get_resp.status_code == status.HTTP_404_NOT_FOUND


async def test_create_move_duplicate_slug(api_client: AsyncClient, session: AsyncSession) -> None:
    await _create_move_via_api(api_client, session, slug="tackle", name="Tackle")
    payload = {
        "slug": "tackle",
        "name": "Tackle2",
        "description": "Dup",
        "move_type": "normal",
        "category": "physical",
        "power": 40,
        "accuracy": 100,
        "pp": 35,
    }
    resp = await api_client.post("/v1/moves", json=payload)
    assert resp.status_code == status.HTTP_409_CONFLICT


async def test_create_move_no_auth(api_client: AsyncClient) -> None:
    api_client.cookies = {}
    payload = {
        "slug": "noauth-move",
        "name": "NoAuth",
        "description": "Test",
        "move_type": "fire",
        "category": "special",
        "power": 50,
        "accuracy": 100,
        "pp": 10,
    }
    resp = await api_client.post("/v1/moves", json=payload)
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── Species Ability Pool ────────────────────────────────


async def _setup_species_and_ability(
    api_client: AsyncClient,
    session: AsyncSession,
) -> tuple[str, str]:
    """Create a species and an ability via API, return (species_id, ability_id)."""
    # Create species
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[
            "species.create",
            "species.update",
            "abilities.create",
            "moves.create",
        ],
        role_slug=f"pool_admin_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    species_resp = await api_client.post(
        "/v1/creatures/species",
        json=build_species_payload(
            slug=f"species-{uuid.uuid4().hex[:8]}",
            tokedex_number=int(uuid.uuid4().int % 90000) + 10000,
        ),
    )
    assert species_resp.status_code == status.HTTP_201_CREATED
    species_id: str = species_resp.json()["id"]

    ability_payload = {
        "slug": f"ability-{uuid.uuid4().hex[:8]}",
        "name": "TestAbility",
        "description": "Test",
        "effect_type": "stat_boost",
        "effect_value": 10,
    }
    ability_resp = await api_client.post("/v1/abilities", json=ability_payload)
    assert ability_resp.status_code == status.HTTP_201_CREATED
    ability_id: str = ability_resp.json()["id"]

    return species_id, ability_id


async def test_add_species_ability(api_client: AsyncClient, session: AsyncSession) -> None:
    species_id, ability_id = await _setup_species_and_ability(api_client, session)
    resp = await api_client.post(
        f"/v1/creatures/species/{species_id}/abilities",
        json={"ability_id": ability_id, "slot": 0},
    )
    assert resp.status_code == status.HTTP_201_CREATED
    data = resp.json()
    assert data["species_id"] == species_id
    assert data["ability_id"] == ability_id
    assert data["slot"] == 0
    assert data["is_hidden"] is False


async def test_add_species_ability_hidden_slot(api_client: AsyncClient, session: AsyncSession) -> None:
    species_id, ability_id = await _setup_species_and_ability(api_client, session)
    resp = await api_client.post(
        f"/v1/creatures/species/{species_id}/abilities",
        json={"ability_id": ability_id, "slot": 2},
    )
    assert resp.status_code == status.HTTP_201_CREATED
    assert resp.json()["is_hidden"] is True


async def test_get_species_abilities(api_client: AsyncClient, session: AsyncSession) -> None:
    species_id, ability_id = await _setup_species_and_ability(api_client, session)
    await api_client.post(
        f"/v1/creatures/species/{species_id}/abilities",
        json={"ability_id": ability_id, "slot": 0},
    )
    api_client.cookies = {}
    resp = await api_client.get(f"/v1/creatures/species/{species_id}/abilities")
    assert resp.status_code == status.HTTP_200_OK
    abilities = resp.json()
    assert len(abilities) == 1
    assert abilities[0]["ability_id"] == ability_id


async def test_get_species_abilities_not_found(api_client: AsyncClient) -> None:
    api_client.cookies = {}
    resp = await api_client.get(f"/v1/creatures/species/{uuid.uuid4()}/abilities")
    assert resp.status_code == status.HTTP_404_NOT_FOUND


async def test_remove_species_ability(api_client: AsyncClient, session: AsyncSession) -> None:
    species_id, ability_id = await _setup_species_and_ability(api_client, session)
    await api_client.post(
        f"/v1/creatures/species/{species_id}/abilities",
        json={"ability_id": ability_id, "slot": 0},
    )
    resp = await api_client.delete(f"/v1/creatures/species/{species_id}/abilities/{ability_id}")
    assert resp.status_code == status.HTTP_204_NO_CONTENT

    # Verify pool is empty
    api_client.cookies = {}
    get_resp = await api_client.get(f"/v1/creatures/species/{species_id}/abilities")
    assert get_resp.status_code == status.HTTP_200_OK
    assert len(get_resp.json()) == 0


async def test_add_species_ability_duplicate(api_client: AsyncClient, session: AsyncSession) -> None:
    species_id, ability_id = await _setup_species_and_ability(api_client, session)
    await api_client.post(
        f"/v1/creatures/species/{species_id}/abilities",
        json={"ability_id": ability_id, "slot": 0},
    )
    resp = await api_client.post(
        f"/v1/creatures/species/{species_id}/abilities",
        json={"ability_id": ability_id, "slot": 1},
    )
    assert resp.status_code == status.HTTP_409_CONFLICT


async def test_add_species_ability_duplicate_slot(api_client: AsyncClient, session: AsyncSession) -> None:
    species_id, ability_id = await _setup_species_and_ability(api_client, session)
    await api_client.post(
        f"/v1/creatures/species/{species_id}/abilities",
        json={"ability_id": ability_id, "slot": 0},
    )
    # Create a second ability
    ability_payload = {
        "slug": f"ability2-{uuid.uuid4().hex[:8]}",
        "name": "TestAbility2",
        "description": "Test2",
        "effect_type": "contact_damage",
        "effect_value": 20,
    }
    ability_resp = await api_client.post("/v1/abilities", json=ability_payload)
    assert ability_resp.status_code == status.HTTP_201_CREATED
    ability_id_2 = ability_resp.json()["id"]

    resp = await api_client.post(
        f"/v1/creatures/species/{species_id}/abilities",
        json={"ability_id": ability_id_2, "slot": 0},
    )
    assert resp.status_code == status.HTTP_409_CONFLICT


async def test_add_species_ability_no_auth(api_client: AsyncClient) -> None:
    api_client.cookies = {}
    resp = await api_client.post(
        f"/v1/creatures/species/{uuid.uuid4()}/abilities",
        json={"ability_id": str(uuid.uuid4()), "slot": 0},
    )
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── Species Learnset ────────────────────────────────────


async def _setup_species_and_move(
    api_client: AsyncClient,
    session: AsyncSession,
) -> tuple[str, str]:
    """Create a species and a move via API, return (species_id, move_id)."""
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[
            "species.create",
            "species.update",
            "moves.create",
        ],
        role_slug=f"learnset_admin_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    species_resp = await api_client.post(
        "/v1/creatures/species",
        json=build_species_payload(
            slug=f"species-{uuid.uuid4().hex[:8]}",
            tokedex_number=int(uuid.uuid4().int % 90000) + 10000,
        ),
    )
    assert species_resp.status_code == status.HTTP_201_CREATED
    species_id: str = species_resp.json()["id"]

    move_payload = {
        "slug": f"move-{uuid.uuid4().hex[:8]}",
        "name": "TestMove",
        "description": "Test move",
        "move_type": "fire",
        "category": "special",
        "power": 60,
        "accuracy": 100,
        "pp": 20,
    }
    move_resp = await api_client.post("/v1/moves", json=move_payload)
    assert move_resp.status_code == status.HTTP_201_CREATED
    move_id: str = move_resp.json()["id"]

    return species_id, move_id


async def test_add_learnset_entry(api_client: AsyncClient, session: AsyncSession) -> None:
    species_id, move_id = await _setup_species_and_move(api_client, session)
    resp = await api_client.post(
        f"/v1/creatures/species/{species_id}/learnset",
        json={"move_id": move_id, "learn_method": "level_up", "level_required": 5},
    )
    assert resp.status_code == status.HTTP_201_CREATED
    data = resp.json()
    assert data["species_id"] == species_id
    assert data["move_id"] == move_id
    assert data["learn_method"] == "level_up"
    assert data["level_required"] == 5


async def test_get_species_learnset(api_client: AsyncClient, session: AsyncSession) -> None:
    species_id, move_id = await _setup_species_and_move(api_client, session)
    await api_client.post(
        f"/v1/creatures/species/{species_id}/learnset",
        json={"move_id": move_id, "learn_method": "level_up", "level_required": 10},
    )
    api_client.cookies = {}
    resp = await api_client.get(f"/v1/creatures/species/{species_id}/learnset")
    assert resp.status_code == status.HTTP_200_OK
    learnset = resp.json()
    assert len(learnset) == 1
    assert learnset[0]["move"]["id"] == move_id
    assert learnset[0]["learn_method"] == "level_up"


async def test_get_species_learnset_not_found(api_client: AsyncClient) -> None:
    api_client.cookies = {}
    resp = await api_client.get(f"/v1/creatures/species/{uuid.uuid4()}/learnset")
    assert resp.status_code == status.HTTP_404_NOT_FOUND


async def test_add_learnset_egg_method(api_client: AsyncClient, session: AsyncSession) -> None:
    species_id, move_id = await _setup_species_and_move(api_client, session)
    resp = await api_client.post(
        f"/v1/creatures/species/{species_id}/learnset",
        json={"move_id": move_id, "learn_method": "egg"},
    )
    assert resp.status_code == status.HTTP_201_CREATED
    assert resp.json()["learn_method"] == "egg"
    assert resp.json()["level_required"] is None


async def test_add_learnset_level_up_without_level_fails(
    api_client: AsyncClient,
    session: AsyncSession,
) -> None:
    species_id, move_id = await _setup_species_and_move(api_client, session)
    resp = await api_client.post(
        f"/v1/creatures/species/{species_id}/learnset",
        json={"move_id": move_id, "learn_method": "level_up"},
    )
    assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


async def test_add_learnset_egg_with_level_fails(
    api_client: AsyncClient,
    session: AsyncSession,
) -> None:
    species_id, move_id = await _setup_species_and_move(api_client, session)
    resp = await api_client.post(
        f"/v1/creatures/species/{species_id}/learnset",
        json={"move_id": move_id, "learn_method": "egg", "level_required": 5},
    )
    assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


async def test_add_learnset_duplicate_fails(api_client: AsyncClient, session: AsyncSession) -> None:
    species_id, move_id = await _setup_species_and_move(api_client, session)
    await api_client.post(
        f"/v1/creatures/species/{species_id}/learnset",
        json={"move_id": move_id, "learn_method": "level_up", "level_required": 5},
    )
    resp = await api_client.post(
        f"/v1/creatures/species/{species_id}/learnset",
        json={"move_id": move_id, "learn_method": "level_up", "level_required": 10},
    )
    assert resp.status_code == status.HTTP_409_CONFLICT


async def test_batch_add_learnset(api_client: AsyncClient, session: AsyncSession) -> None:
    species_id, move_id = await _setup_species_and_move(api_client, session)

    # Create a second move
    move_payload = {
        "slug": f"move2-{uuid.uuid4().hex[:8]}",
        "name": "TestMove2",
        "description": "Second test move",
        "move_type": "water",
        "category": "special",
        "power": 80,
        "accuracy": 100,
        "pp": 15,
    }
    move_resp = await api_client.post("/v1/moves", json=move_payload)
    assert move_resp.status_code == status.HTTP_201_CREATED
    move_id_2 = move_resp.json()["id"]

    resp = await api_client.post(
        f"/v1/creatures/species/{species_id}/learnset/batch",
        json=[
            {"move_id": move_id, "learn_method": "level_up", "level_required": 1},
            {"move_id": move_id_2, "learn_method": "egg"},
        ],
    )
    assert resp.status_code == status.HTTP_201_CREATED
    data = resp.json()
    assert len(data) == 2


async def test_remove_learnset_entry(api_client: AsyncClient, session: AsyncSession) -> None:
    species_id, move_id = await _setup_species_and_move(api_client, session)
    add_resp = await api_client.post(
        f"/v1/creatures/species/{species_id}/learnset",
        json={"move_id": move_id, "learn_method": "level_up", "level_required": 5},
    )
    entry_id = add_resp.json()["id"]

    resp = await api_client.delete(f"/v1/creatures/species/{species_id}/learnset/{entry_id}")
    assert resp.status_code == status.HTTP_204_NO_CONTENT

    # Verify learnset is empty
    api_client.cookies = {}
    get_resp = await api_client.get(f"/v1/creatures/species/{species_id}/learnset")
    assert get_resp.status_code == status.HTTP_200_OK
    assert len(get_resp.json()) == 0


async def test_remove_learnset_entry_not_found(api_client: AsyncClient, session: AsyncSession) -> None:
    species_id, _ = await _setup_species_and_move(api_client, session)
    resp = await api_client.delete(f"/v1/creatures/species/{species_id}/learnset/{uuid.uuid4()}")
    assert resp.status_code == status.HTTP_404_NOT_FOUND


async def test_add_learnset_no_auth(api_client: AsyncClient) -> None:
    api_client.cookies = {}
    resp = await api_client.post(
        f"/v1/creatures/species/{uuid.uuid4()}/learnset",
        json={"move_id": str(uuid.uuid4()), "learn_method": "egg"},
    )
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED
