import uuid
from typing import TYPE_CHECKING

import pytest
from fastapi import status

from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from src.modules.characters.models import PlayerCharacter
from src.modules.maps.models import Map
from tests.factories.characters import build_character_payload
from tests.integration.conftest import create_jwt_service

if TYPE_CHECKING:
    from httpx import AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession

CHARACTER_PERMISSIONS = [
    "characters.list",
    "characters.read",
]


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


@pytest.fixture(autouse=True)
async def default_map(session: AsyncSession) -> dict[str, object]:
    m = Map(
        slug="starter-town",
        name="Starter Town",
        tiled_map_path="maps/starter.tmx",
        width=20,
        height=20,
        default_spawn_x=10,
        default_spawn_y=10,
        is_default=True,
    )
    session.add(m)
    await session.flush()
    return {"id": m.id, "default_spawn_x": m.default_spawn_x, "default_spawn_y": m.default_spawn_y}


@pytest.fixture
async def player_client(
    api_client: AsyncClient,
    session: AsyncSession,
) -> AsyncClient:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_role",
        public_key="a" * 64,
    )
    api_client.cookies = _auth_cookies(user.id, perms)
    return api_client


@pytest.fixture
async def admin_client(
    api_client: AsyncClient,
    session: AsyncSession,
) -> AsyncClient:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=CHARACTER_PERMISSIONS,
        role_slug="char_admin",
        public_key="b" * 64,
    )
    api_client.cookies = _auth_cookies(user.id, perms)
    return api_client


# ── Integration Tests ─────────────────────────────────────


async def test_get_my_character_not_exists(
    player_client: AsyncClient,
) -> None:
    """GET /v1/characters/me returns 404 when no character exists."""
    response = await player_client.get("/v1/characters/me")
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_no_wallet_user_can_access_characters(
    api_client: AsyncClient,
    session: AsyncSession,
) -> None:
    """Users without public_key (no wallet) can now manage characters."""
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="no_wallet_role",
        public_key=None,
    )
    api_client.cookies = _auth_cookies(user.id, perms)
    # Should get 404 (no character yet), not 422 (validation error)
    response = await api_client.get("/v1/characters/me")
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_create_character_endpoint(
    player_client: AsyncClient,
    default_map: dict[str, object],
) -> None:
    """POST /v1/characters/me creates character with default map spawn."""
    response = await player_client.post(
        "/v1/characters/me",
        json=build_character_payload(display_name="TestHero"),
    )
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["display_name"] == "TestHero"
    assert data["current_map_id"] == str(default_map["id"])
    assert data["x"] == 10
    assert data["y"] == 10


async def test_get_my_character_endpoint(
    player_client: AsyncClient,
) -> None:
    """GET /v1/characters/me returns character data."""
    await player_client.post(
        "/v1/characters/me",
        json=build_character_payload(display_name="GetMeHero"),
    )
    response = await player_client.get("/v1/characters/me")
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["display_name"] == "GetMeHero"


async def test_patch_character_endpoint(
    player_client: AsyncClient,
) -> None:
    """PATCH /v1/characters/me updates character."""
    await player_client.post(
        "/v1/characters/me",
        json=build_character_payload(display_name="PatchHero"),
    )
    response = await player_client.patch(
        "/v1/characters/me",
        json={"display_name": "UpdatedHero"},
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["display_name"] == "UpdatedHero"


async def test_duplicate_character_endpoint(
    player_client: AsyncClient,
) -> None:
    """POST /v1/characters/me twice returns 409."""
    await player_client.post(
        "/v1/characters/me",
        json=build_character_payload(display_name="DupeHero"),
    )
    response = await player_client.post(
        "/v1/characters/me",
        json=build_character_payload(display_name="DupeHero2"),
    )
    assert response.status_code == status.HTTP_409_CONFLICT


async def test_get_public_profile_endpoint(
    player_client: AsyncClient,
) -> None:
    """GET /v1/characters/{id}/public returns limited data without user_id."""
    create_resp = await player_client.post(
        "/v1/characters/me",
        json=build_character_payload(display_name="PublicHero"),
    )
    char_id = create_resp.json()["id"]

    response = await player_client.get(f"/v1/characters/{char_id}/public")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["display_name"] == "PublicHero"
    assert "user_id" not in data


async def test_list_characters_admin_endpoint(
    admin_client: AsyncClient,
    session: AsyncSession,
) -> None:
    """GET /v1/characters returns paginated list for admin."""
    # Create a character for another user
    another_user = User(
        id=uuid.uuid4(),
        public_key="c" * 64,
        wallet_addresses=[],
    )
    session.add(another_user)
    await session.flush()

    char = PlayerCharacter(
        user_id=another_user.id,
        display_name="ListHero",
        current_map_id=None,
    )
    session.add(char)
    await session.flush()

    response = await admin_client.get("/v1/characters?limit=10&offset=0")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert "items" in data
    assert "total" in data
    assert data["total"] >= 1


async def test_get_character_by_id_admin_endpoint(
    admin_client: AsyncClient,
    session: AsyncSession,
) -> None:
    """GET /v1/characters/{id} returns full data for admin."""
    another_user = User(
        id=uuid.uuid4(),
        public_key="d" * 64,
        wallet_addresses=[],
    )
    session.add(another_user)
    await session.flush()

    char = PlayerCharacter(
        user_id=another_user.id,
        display_name="AdminViewHero",
        current_map_id=None,
    )
    session.add(char)
    await session.flush()
    char_id = str(char.id)

    response = await admin_client.get(f"/v1/characters/{char_id}")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["display_name"] == "AdminViewHero"
    assert "user_id" in data
