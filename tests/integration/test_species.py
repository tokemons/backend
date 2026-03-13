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
    assert data["pokedex_number"] == 1  # backwards compat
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
