import uuid
from typing import TYPE_CHECKING

import pytest
from fastapi import status

from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from src.modules.characters.models import PlayerCharacter
from src.modules.creature_species.constants import CreatureType
from src.modules.creature_species.models import CreatureSpecies
from src.modules.player_creatures.models import StarterSpecies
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


async def _create_character(
    session: "AsyncSession",
    user: User,
) -> PlayerCharacter:
    assert user.public_key is not None
    char = PlayerCharacter(
        id=uuid.uuid4(),
        user_id=user.public_key,
        display_name=f"hero-{uuid.uuid4().hex[:8]}",
    )
    session.add(char)
    await session.flush()
    return char


async def _create_starter(
    session: "AsyncSession",
    species_id: uuid.UUID,
    display_order: int = 0,
) -> StarterSpecies:
    starter = StarterSpecies(
        id=uuid.uuid4(),
        species_id=species_id,
        display_order=display_order,
        is_active=True,
    )
    session.add(starter)
    await session.flush()
    return starter


@pytest.fixture(autouse=True)
async def _seed_player_role(session: "AsyncSession") -> None:
    role = Role(id=uuid.uuid4(), slug="player", name="Player")
    session.add(role)
    await session.flush()


# ── Grant (admin) ────────────────────────────────────────


async def test_grant_creature(api_client: "AsyncClient", session: "AsyncSession") -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["player_creatures.grant"],
        role_slug="pc_grant_admin",
        public_key="pc1" * 16,
    )
    char = await _create_character(session, admin)
    species = await _create_species(session)
    char_id = char.id
    species_id = species.id
    api_client.cookies = _auth_cookies(admin.id, perms)

    payload = {
        "owner_character_id": str(char_id),
        "species_id": str(species_id),
        "level": 10,
    }
    response = await api_client.post("/v1/player-creatures/grant", json=payload)
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["owner_character_id"] == str(char_id)
    assert data["species_id"] == str(species_id)
    assert data["level"] == 10
    assert "id" in data


async def test_grant_creature_unauthorized(api_client: "AsyncClient") -> None:
    api_client.cookies = {}
    payload = {
        "owner_character_id": str(uuid.uuid4()),
        "species_id": str(uuid.uuid4()),
    }
    response = await api_client.post("/v1/player-creatures/grant", json=payload)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_grant_creature_forbidden(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="pc_noperm",
        public_key="pc2" * 16,
    )
    api_client.cookies = _auth_cookies(user.id, perms)

    payload = {
        "owner_character_id": str(uuid.uuid4()),
        "species_id": str(uuid.uuid4()),
    }
    response = await api_client.post("/v1/player-creatures/grant", json=payload)
    assert response.status_code == status.HTTP_403_FORBIDDEN


# ── CRUD flow ────────────────────────────────────────────


async def test_creature_crud_flow(api_client: "AsyncClient", session: "AsyncSession") -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["player_creatures.grant"],
        role_slug="pc_crud_admin",
        public_key="pc3" * 16,
    )
    char = await _create_character(session, admin)
    species = await _create_species(session, tokedex_number=100)
    char_id = char.id
    species_id = species.id
    api_client.cookies = _auth_cookies(admin.id, perms)

    # Grant creature
    grant_payload = {
        "owner_character_id": str(char_id),
        "species_id": str(species_id),
        "level": 5,
        "nickname": "Sparky",
    }
    grant_resp = await api_client.post("/v1/player-creatures/grant", json=grant_payload)
    assert grant_resp.status_code == status.HTTP_201_CREATED
    creature_id = grant_resp.json()["id"]

    # Get creature by id
    get_resp = await api_client.get(f"/v1/player-creatures/{creature_id}")
    assert get_resp.status_code == status.HTTP_200_OK
    assert get_resp.json()["nickname"] == "Sparky"

    # List my creatures
    list_resp = await api_client.get("/v1/player-creatures/mine")
    assert list_resp.status_code == status.HTTP_200_OK
    list_data = list_resp.json()
    assert list_data["total"] == 1
    assert len(list_data["items"]) == 1

    # Update creature nickname
    patch_resp = await api_client.patch(
        f"/v1/player-creatures/{creature_id}",
        json={"nickname": "Thunder"},
    )
    assert patch_resp.status_code == status.HTTP_200_OK
    assert patch_resp.json()["nickname"] == "Thunder"


# ── Starters ─────────────────────────────────────────────


async def test_starter_flow(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="pc_starter_user",
        public_key="pc4" * 16,
    )
    char = await _create_character(session, user)
    species = await _create_species(session, tokedex_number=200)
    char_id = char.id
    species_id = species.id
    await _create_starter(session, species_id)
    api_client.cookies = _auth_cookies(user.id, perms)

    # List starters
    starters_resp = await api_client.get("/v1/player-creatures/starters")
    assert starters_resp.status_code == status.HTTP_200_OK
    assert len(starters_resp.json()) >= 1

    # Choose starter
    choose_resp = await api_client.post(
        "/v1/player-creatures/choose-starter",
        json={"species_id": str(species_id)},
    )
    assert choose_resp.status_code == status.HTTP_201_CREATED
    creature_data = choose_resp.json()
    assert creature_data["level"] == 5
    assert creature_data["owner_character_id"] == str(char_id)

    # Party should have 1 slot
    party_resp = await api_client.get("/v1/player-creatures/party")
    assert party_resp.status_code == status.HTTP_200_OK
    party_data = party_resp.json()
    assert len(party_data) == 1
    assert party_data[0]["slot"] == 0


async def test_choose_starter_twice_fails(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="pc_starter_twice",
        public_key="pc5" * 16,
    )
    await _create_character(session, user)
    species = await _create_species(session, tokedex_number=201)
    species_id = species.id
    await _create_starter(session, species_id)
    api_client.cookies = _auth_cookies(user.id, perms)

    # First choose succeeds
    resp1 = await api_client.post(
        "/v1/player-creatures/choose-starter",
        json={"species_id": str(species_id)},
    )
    assert resp1.status_code == status.HTTP_201_CREATED

    # Second choose fails
    resp2 = await api_client.post(
        "/v1/player-creatures/choose-starter",
        json={"species_id": str(species_id)},
    )
    assert resp2.status_code == status.HTTP_409_CONFLICT


# ── Party management ─────────────────────────────────────


async def test_party_management(api_client: "AsyncClient", session: "AsyncSession") -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["player_creatures.grant"],
        role_slug="pc_party_admin",
        public_key="pc6" * 16,
    )
    char = await _create_character(session, admin)
    species = await _create_species(session, tokedex_number=300)
    char_id = char.id
    species_id = species.id
    api_client.cookies = _auth_cookies(admin.id, perms)

    # Grant two creatures
    creature_ids = []
    for _ in range(2):
        resp = await api_client.post(
            "/v1/player-creatures/grant",
            json={
                "owner_character_id": str(char_id),
                "species_id": str(species_id),
            },
        )
        assert resp.status_code == status.HTTP_201_CREATED
        creature_ids.append(resp.json()["id"])

    # Add to party
    add_resp = await api_client.post(
        "/v1/player-creatures/party/add",
        json={"creature_id": creature_ids[0], "slot": 0},
    )
    assert add_resp.status_code == status.HTTP_201_CREATED

    add_resp2 = await api_client.post(
        "/v1/player-creatures/party/add",
        json={"creature_id": creature_ids[1], "slot": 1},
    )
    assert add_resp2.status_code == status.HTTP_201_CREATED

    # Get party
    party_resp = await api_client.get("/v1/player-creatures/party")
    assert party_resp.status_code == status.HTTP_200_OK
    assert len(party_resp.json()) == 2

    # Reorder party
    reorder_resp = await api_client.put(
        "/v1/player-creatures/party",
        json=[
            {"creature_id": creature_ids[1], "slot": 0},
            {"creature_id": creature_ids[0], "slot": 1},
        ],
    )
    assert reorder_resp.status_code == status.HTTP_200_OK
    reordered = reorder_resp.json()
    assert reordered[0]["creature_id"] == creature_ids[1]
    assert reordered[0]["slot"] == 0

    # Remove from party
    del_resp = await api_client.delete("/v1/player-creatures/party/0")
    assert del_resp.status_code == status.HTTP_204_NO_CONTENT

    # Verify party has 1 slot left
    party_resp2 = await api_client.get("/v1/player-creatures/party")
    assert len(party_resp2.json()) == 1
