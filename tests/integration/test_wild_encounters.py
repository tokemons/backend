import uuid
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from fastapi import status

from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from src.modules.characters.models import PlayerCharacter
from src.modules.creature_species.models import CreatureSpecies
from src.modules.maps.models import Map
from src.modules.wild_encounters.models import WildSpawnSpecies, WildSpawnZone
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


async def _create_map(
    session: "AsyncSession",
    *,
    width: int = 20,
    height: int = 20,
) -> Map:
    m = Map(
        id=uuid.uuid4(),
        slug=f"test-map-{uuid.uuid4().hex[:8]}",
        name="Test Map",
        tiled_map_path="maps/test.tmx",
        width=width,
        height=height,
    )
    session.add(m)
    await session.flush()
    return m


async def _create_creature_species(
    session: "AsyncSession",
    *,
    slug: str | None = None,
    tokedex_number: int | None = None,
) -> CreatureSpecies:
    species = CreatureSpecies(
        id=uuid.uuid4(),
        slug=slug or f"species-{uuid.uuid4().hex[:8]}",
        name="Test Species",
        tokedex_number=tokedex_number or hash(uuid.uuid4()) % 100000,
        base_hp=45,
        base_attack=49,
        base_defense=49,
        base_special_attack=65,
        base_special_defense=65,
        base_speed=45,
        base_experience_yield=64,
        primary_type="fire",
    )
    session.add(species)
    await session.flush()
    return species


async def _create_spawn_zone(
    session: "AsyncSession",
    map_id: uuid.UUID,
    *,
    x: int = 0,
    y: int = 0,
    width: int = 10,
    height: int = 10,
    encounter_chance: int = 100,
    is_active: bool = True,
) -> WildSpawnZone:
    zone = WildSpawnZone(
        id=uuid.uuid4(),
        map_id=map_id,
        name="Test Zone",
        x=x,
        y=y,
        width=width,
        height=height,
        encounter_chance=encounter_chance,
        min_level=1,
        max_level=5,
        is_active=is_active,
    )
    session.add(zone)
    await session.flush()
    return zone


async def _create_character(
    session: "AsyncSession",
    user_id: uuid.UUID,
    *,
    map_id: uuid.UUID | None = None,
    x: int = 5,
    y: int = 5,
) -> PlayerCharacter:
    character = PlayerCharacter(
        id=uuid.uuid4(),
        user_id=user_id,
        display_name=f"Hero-{uuid.uuid4().hex[:8]}",
        current_map_id=map_id,
        x=x,
        y=y,
    )
    session.add(character)
    await session.flush()
    return character


@pytest.fixture(autouse=True)
async def _seed_player_role(session: "AsyncSession") -> None:
    role = Role(id=uuid.uuid4(), slug="player", name="Player")
    session.add(role)
    await session.flush()


# ── Spawn Zones: Create ─────────────────────────────────


async def test_create_spawn_zone(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_create_admin",
        public_key="w1" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    game_map = await _create_map(session)
    map_id = str(game_map.id)

    payload = {
        "map_id": map_id,
        "name": "Grass Patch",
        "x": 5,
        "y": 5,
        "width": 3,
        "height": 3,
        "encounter_chance": 50,
        "min_level": 1,
        "max_level": 10,
    }
    response = await api_client.post("/v1/wild/spawn-zones", json=payload)
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["name"] == "Grass Patch"
    assert data["encounter_chance"] == 50
    assert data["map_id"] == map_id
    assert "id" in data


async def test_create_spawn_zone_out_of_bounds(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_oob_admin",
        public_key="w2" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    game_map = await _create_map(session, width=10, height=10)

    payload = {
        "map_id": str(game_map.id),
        "x": 15,
        "y": 5,
        "width": 1,
        "height": 1,
    }
    response = await api_client.post("/v1/wild/spawn-zones", json=payload)
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


async def test_create_spawn_zone_map_not_found(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_mapnf_admin",
        public_key="w3" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    fake_map_id = str(uuid.uuid4())
    payload = {
        "map_id": fake_map_id,
        "x": 0,
        "y": 0,
        "width": 1,
        "height": 1,
    }
    response = await api_client.post("/v1/wild/spawn-zones", json=payload)
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_create_spawn_zone_unauthorized(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    api_client.cookies = {}
    payload = {
        "map_id": str(uuid.uuid4()),
        "x": 0,
        "y": 0,
    }
    response = await api_client.post("/v1/wild/spawn-zones", json=payload)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_create_spawn_zone_forbidden(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="noperm_wild",
        public_key="w4" * 32,
    )
    api_client.cookies = _auth_cookies(user.id, perms)

    payload = {
        "map_id": str(uuid.uuid4()),
        "x": 0,
        "y": 0,
    }
    response = await api_client.post("/v1/wild/spawn-zones", json=payload)
    assert response.status_code == status.HTTP_403_FORBIDDEN


# ── Spawn Zones: Get ─────────────────────────────────────


async def test_get_spawn_zone(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="wild_get_user",
        public_key="w5" * 32,
    )
    api_client.cookies = _auth_cookies(user.id, perms)

    game_map = await _create_map(session)
    zone = await _create_spawn_zone(session, game_map.id, x=2, y=2, width=5, height=5)

    response = await api_client.get(f"/v1/wild/spawn-zones/{zone.id}")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["id"] == str(zone.id)
    assert data["encounter_chance"] == 100
    assert "species" in data


async def test_get_spawn_zone_not_found(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="wild_getnf_user",
        public_key="w6" * 32,
    )
    api_client.cookies = _auth_cookies(user.id, perms)

    fake_id = str(uuid.uuid4())
    response = await api_client.get(f"/v1/wild/spawn-zones/{fake_id}")
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Spawn Zones: List by Map ─────────────────────────────


async def test_list_spawn_zones_for_map(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="wild_list_user",
        public_key="w7" * 32,
    )
    api_client.cookies = _auth_cookies(user.id, perms)

    game_map = await _create_map(session)
    await _create_spawn_zone(session, game_map.id, x=0, y=0, width=5, height=5)
    await _create_spawn_zone(session, game_map.id, x=5, y=5, width=5, height=5)

    response = await api_client.get(f"/v1/wild/spawn-zones/map/{game_map.id}")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 2
    assert len(data["items"]) == 2
    assert "has_more" in data


async def test_list_spawn_zones_pagination(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="wild_pag_user",
        public_key="w8" * 32,
    )
    api_client.cookies = _auth_cookies(user.id, perms)

    game_map = await _create_map(session)
    for i in range(5):
        await _create_spawn_zone(session, game_map.id, x=i * 2, y=0, width=2, height=2)

    response = await api_client.get(f"/v1/wild/spawn-zones/map/{game_map.id}?limit=2&offset=0")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 5
    assert len(data["items"]) == 2
    assert data["has_more"] is True


async def test_list_spawn_zones_empty_map(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="wild_empty_user",
        public_key="w9" * 32,
    )
    api_client.cookies = _auth_cookies(user.id, perms)

    fake_map_id = str(uuid.uuid4())
    response = await api_client.get(f"/v1/wild/spawn-zones/map/{fake_map_id}")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 0
    assert data["items"] == []


# ── Spawn Zones: Update ──────────────────────────────────


async def test_update_spawn_zone(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_upd_admin",
        public_key="wa" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    game_map = await _create_map(session)
    zone = await _create_spawn_zone(session, game_map.id, x=0, y=0, width=5, height=5)

    response = await api_client.patch(
        f"/v1/wild/spawn-zones/{zone.id}",
        json={"name": "Updated Zone", "encounter_chance": 75},
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["name"] == "Updated Zone"
    assert data["encounter_chance"] == 75


async def test_update_spawn_zone_not_found(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_updnf_admin",
        public_key="wb" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    fake_id = str(uuid.uuid4())
    response = await api_client.patch(
        f"/v1/wild/spawn-zones/{fake_id}",
        json={"name": "Nope"},
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Spawn Zones: Delete ──────────────────────────────────


async def test_delete_spawn_zone(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_del_admin",
        public_key="wc" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    game_map = await _create_map(session)
    zone = await _create_spawn_zone(session, game_map.id, x=0, y=0, width=5, height=5)

    response = await api_client.delete(f"/v1/wild/spawn-zones/{zone.id}")
    assert response.status_code == status.HTTP_204_NO_CONTENT

    # Verify zone is gone
    get_resp = await api_client.get(f"/v1/wild/spawn-zones/{zone.id}")
    assert get_resp.status_code == status.HTTP_404_NOT_FOUND


async def test_delete_spawn_zone_not_found(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_delnf_admin",
        public_key="wd" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    fake_id = str(uuid.uuid4())
    response = await api_client.delete(f"/v1/wild/spawn-zones/{fake_id}")
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Spawn Species: Add to Zone ───────────────────────────


async def test_add_species_to_zone(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_addsp_admin",
        public_key="we" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    game_map = await _create_map(session)
    zone = await _create_spawn_zone(session, game_map.id, x=0, y=0, width=10, height=10)
    species = await _create_creature_species(session, slug="bulbasaur", tokedex_number=1)
    zone_id = str(zone.id)
    species_id = str(species.id)

    payload = {
        "species_id": species_id,
        "weight": 100,
    }
    response = await api_client.post(
        f"/v1/wild/spawn-zones/{zone_id}/species",
        json=payload,
    )
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["species_id"] == species_id
    assert data["spawn_zone_id"] == zone_id
    assert data["weight"] == 100


async def test_add_species_to_zone_duplicate(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_dupsp_admin",
        public_key="wf" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    game_map = await _create_map(session)
    zone = await _create_spawn_zone(session, game_map.id, x=0, y=0, width=10, height=10)
    species = await _create_creature_species(session, slug="charmander", tokedex_number=4)
    zone_id = str(zone.id)
    species_id = str(species.id)

    payload = {"species_id": species_id, "weight": 100}
    resp1 = await api_client.post(f"/v1/wild/spawn-zones/{zone_id}/species", json=payload)
    assert resp1.status_code == status.HTTP_201_CREATED

    resp2 = await api_client.post(f"/v1/wild/spawn-zones/{zone_id}/species", json=payload)
    assert resp2.status_code == status.HTTP_409_CONFLICT


async def test_add_species_zone_not_found(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_spznf_admin",
        public_key="wg" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    species = await _create_creature_species(session, slug="squirtle", tokedex_number=7)

    fake_zone_id = str(uuid.uuid4())
    payload = {"species_id": str(species.id), "weight": 100}
    response = await api_client.post(f"/v1/wild/spawn-zones/{fake_zone_id}/species", json=payload)
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_add_species_species_not_found(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_spnf_admin",
        public_key="wh" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    game_map = await _create_map(session)
    zone = await _create_spawn_zone(session, game_map.id, x=0, y=0, width=10, height=10)

    fake_species_id = str(uuid.uuid4())
    payload = {"species_id": fake_species_id, "weight": 100}
    response = await api_client.post(f"/v1/wild/spawn-zones/{zone.id}/species", json=payload)
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Spawn Species: Update ────────────────────────────────


async def test_update_species_entry(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_updsp_admin",
        public_key="wi" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    game_map = await _create_map(session)
    zone = await _create_spawn_zone(session, game_map.id, x=0, y=0, width=10, height=10)
    species = await _create_creature_species(session, slug="pikachu", tokedex_number=25)

    spawn_species = WildSpawnSpecies(
        id=uuid.uuid4(),
        spawn_zone_id=zone.id,
        species_id=species.id,
        weight=100,
        spawn_time_periods=[],
    )
    session.add(spawn_species)
    await session.flush()

    response = await api_client.patch(
        f"/v1/wild/spawn-zones/species/{spawn_species.id}",
        json={"weight": 200},
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["weight"] == 200


async def test_update_species_entry_not_found(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_updspnf_admin",
        public_key="wj" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    fake_id = str(uuid.uuid4())
    response = await api_client.patch(
        f"/v1/wild/spawn-zones/species/{fake_id}",
        json={"weight": 200},
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Spawn Species: Remove ────────────────────────────────


async def test_remove_species_from_zone(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_rmsp_admin",
        public_key="wk" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    game_map = await _create_map(session)
    zone = await _create_spawn_zone(session, game_map.id, x=0, y=0, width=10, height=10)
    species = await _create_creature_species(session, slug="eevee", tokedex_number=133)

    spawn_species = WildSpawnSpecies(
        id=uuid.uuid4(),
        spawn_zone_id=zone.id,
        species_id=species.id,
        weight=100,
        spawn_time_periods=[],
    )
    session.add(spawn_species)
    await session.flush()

    response = await api_client.delete(f"/v1/wild/spawn-zones/species/{spawn_species.id}")
    assert response.status_code == status.HTTP_204_NO_CONTENT


async def test_remove_species_not_found(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["wild.manage"],
        role_slug="wild_rmspnf_admin",
        public_key="wl" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    fake_id = str(uuid.uuid4())
    response = await api_client.delete(f"/v1/wild/spawn-zones/species/{fake_id}")
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Encounters: Trigger ──────────────────────────────────


async def test_trigger_encounter_no_zones(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_enc_none",
        public_key="wm" * 32,
    )
    game_map = await _create_map(session)
    await _create_character(session, user.id, map_id=game_map.id, x=5, y=5)

    api_client.cookies = _auth_cookies(user.id, perms)
    response = await api_client.post("/v1/wild/encounter")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["encountered"] is False
    assert data["creature"] is None


async def test_trigger_encounter_no_map(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_enc_nomap",
        public_key="wn" * 32,
    )
    await _create_character(session, user.id, map_id=None)

    api_client.cookies = _auth_cookies(user.id, perms)
    response = await api_client.post("/v1/wild/encounter")
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


async def test_trigger_encounter_with_species(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_enc_hit",
        public_key="wo" * 32,
    )

    game_map = await _create_map(session)
    zone = await _create_spawn_zone(
        session,
        game_map.id,
        x=0,
        y=0,
        width=10,
        height=10,
        encounter_chance=100,
    )
    species = await _create_creature_species(session, slug="rattata", tokedex_number=19)
    species_id = str(species.id)

    spawn_species = WildSpawnSpecies(
        id=uuid.uuid4(),
        spawn_zone_id=zone.id,
        species_id=species.id,
        weight=100,
        spawn_time_periods=[],
    )
    session.add(spawn_species)
    await session.flush()

    await _create_character(session, user.id, map_id=game_map.id, x=5, y=5)

    api_client.cookies = _auth_cookies(user.id, perms)

    # Patch random.randint to always return 1 (encounter_chance=100, roll=1 -> hit)
    with patch("src.modules.wild_encounters.services.encounter_services.random.randint", return_value=1):
        response = await api_client.post("/v1/wild/encounter")

    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["encountered"] is True
    assert data["creature"] is not None
    assert data["creature"]["species_id"] == species_id
    assert data["creature"]["level"] >= 1
    assert data["creature"]["level"] <= 5


async def test_trigger_encounter_unauthenticated(
    api_client: "AsyncClient",
) -> None:
    api_client.cookies = {}
    response = await api_client.post("/v1/wild/encounter")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_trigger_encounter_no_character(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_enc_nochar",
        public_key="wp" * 32,
    )
    # No character created for this user

    api_client.cookies = _auth_cookies(user.id, perms)
    response = await api_client.post("/v1/wild/encounter")
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_trigger_encounter_miss(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    """Encounter chance roll misses -- no encounter."""
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_enc_miss",
        public_key="wq" * 32,
    )

    game_map = await _create_map(session)
    zone = await _create_spawn_zone(
        session,
        game_map.id,
        x=0,
        y=0,
        width=10,
        height=10,
        encounter_chance=10,
    )
    species = await _create_creature_species(session, slug="pidgey", tokedex_number=16)

    spawn_species = WildSpawnSpecies(
        id=uuid.uuid4(),
        spawn_zone_id=zone.id,
        species_id=species.id,
        weight=100,
        spawn_time_periods=[],
    )
    session.add(spawn_species)
    await session.flush()

    await _create_character(session, user.id, map_id=game_map.id, x=5, y=5)

    api_client.cookies = _auth_cookies(user.id, perms)

    # Patch random.randint to return 100 (encounter_chance=10, roll=100 -> miss)
    with patch("src.modules.wild_encounters.services.encounter_services.random.randint", return_value=100):
        response = await api_client.post("/v1/wild/encounter")

    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["encountered"] is False
    assert data["creature"] is None
