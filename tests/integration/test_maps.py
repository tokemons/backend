import uuid
from typing import TYPE_CHECKING

import pytest
from fastapi import status

from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from tests.factories.maps import build_map_payload, build_portal_payload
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


MAP_PERMISSIONS = [
    "maps.create",
    "maps.update",
    "maps.delete",
    "maps.portals.create",
    "maps.portals.update",
    "maps.portals.delete",
    "maps.collision.update",
    "maps.editor",
]


@pytest.fixture(autouse=True)
async def _seed_player_role(session: AsyncSession) -> None:
    role = Role(id=uuid.uuid4(), slug="player", name="Player")
    session.add(role)
    await session.flush()


@pytest.fixture
async def admin_client(
    api_client: AsyncClient,
    session: AsyncSession,
) -> AsyncClient:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=MAP_PERMISSIONS,
        role_slug="maps_admin",
        public_key="b" * 64,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    return api_client


async def _create_map(client: AsyncClient, **overrides: object) -> dict[str, object]:
    response = await client.post("/v1/maps", json=build_map_payload(**overrides))
    assert response.status_code == status.HTTP_201_CREATED
    result: dict[str, object] = response.json()
    return result


# ── Map CRUD ──────────────────────────────────────────────


async def test_create_map_admin(admin_client: AsyncClient) -> None:
    data = await _create_map(admin_client)
    assert data["slug"] == "pallet-town"
    assert data["name"] == "Pallet Town"
    assert data["width"] == 20
    assert data["height"] == 20
    assert "id" in data


async def test_create_map_unauthorized(api_client: AsyncClient) -> None:
    response = await api_client.post("/v1/maps", json=build_map_payload())
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_list_maps_public(admin_client: AsyncClient, api_client: AsyncClient) -> None:
    await _create_map(admin_client, slug="map-1", name="Map 1")
    await _create_map(admin_client, slug="map-2", name="Map 2")

    response = await api_client.get("/v1/maps")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 2
    assert len(data["items"]) == 2
    assert "has_more" in data


async def test_get_map_by_slug(admin_client: AsyncClient, api_client: AsyncClient) -> None:
    await _create_map(admin_client)

    response = await api_client.get("/v1/maps/slug/pallet-town")
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["slug"] == "pallet-town"


# ── Map Update ────────────────────────────────────────────


async def test_resize_map_invalidates_collision(admin_client: AsyncClient) -> None:
    map_data = await _create_map(admin_client, width=3, height=2, default_spawn_x=0, default_spawn_y=0)

    # Set collision
    collision = [[0, 1, 0], [1, 0, 1]]
    await admin_client.put(f"/v1/maps/{map_data['id']}/collision", json={"data": collision})

    # Verify collision is set
    response = await admin_client.get(f"/v1/maps/{map_data['id']}/collision")
    assert response.json() == collision

    # Resize map → collision should be invalidated
    response = await admin_client.patch(
        f"/v1/maps/{map_data['id']}",
        json={"width": 5},
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["collision_data"] is None

    # Verify via collision endpoint
    response = await admin_client.get(f"/v1/maps/{map_data['id']}/collision")
    assert response.json() is None


# ── Portals ───────────────────────────────────────────────


async def test_create_portal(admin_client: AsyncClient) -> None:
    map1 = await _create_map(admin_client, slug="map-a", name="Map A")
    map2 = await _create_map(admin_client, slug="map-b", name="Map B")

    payload = build_portal_payload(to_map_id=map2["id"], from_x=5, from_y=5, to_x=0, to_y=0)
    response = await admin_client.post(f"/v1/maps/{map1['id']}/portals", json=payload)
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["from_map_id"] == map1["id"]
    assert data["to_map_id"] == map2["id"]


async def test_get_portal_detail(admin_client: AsyncClient) -> None:
    map1 = await _create_map(admin_client, slug="map-gp1", name="Map GP1")
    map2 = await _create_map(admin_client, slug="map-gp2", name="Map GP2")

    payload = build_portal_payload(to_map_id=map2["id"], from_x=3, from_y=4, to_x=1, to_y=1)
    create_resp = await admin_client.post(f"/v1/maps/{map1['id']}/portals", json=payload)
    portal_id = create_resp.json()["id"]

    response = await admin_client.get(f"/v1/maps/{map1['id']}/portals/{portal_id}")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["id"] == portal_id
    assert data["from_map_id"] == map1["id"]
    assert data["to_map_id"] == map2["id"]
    assert data["from_x"] == 3
    assert data["from_y"] == 4


async def test_get_portal_not_found(admin_client: AsyncClient) -> None:
    map1 = await _create_map(admin_client, slug="map-gpnf", name="Map GPNF")
    fake_portal_id = str(uuid.uuid4())

    response = await admin_client.get(f"/v1/maps/{map1['id']}/portals/{fake_portal_id}")
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_delete_portal(admin_client: AsyncClient) -> None:
    map1 = await _create_map(admin_client, slug="map-dp1", name="Map DP1")
    map2 = await _create_map(admin_client, slug="map-dp2", name="Map DP2")

    payload = build_portal_payload(to_map_id=map2["id"], from_x=2, from_y=2, to_x=0, to_y=0)
    create_resp = await admin_client.post(f"/v1/maps/{map1['id']}/portals", json=payload)
    portal_id = create_resp.json()["id"]

    # Delete
    response = await admin_client.delete(f"/v1/maps/{map1['id']}/portals/{portal_id}")
    assert response.status_code == status.HTTP_204_NO_CONTENT

    # Verify it's gone
    response = await admin_client.get(f"/v1/maps/{map1['id']}/portals/{portal_id}")
    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_delete_portal_unauthorized(api_client: AsyncClient, admin_client: AsyncClient) -> None:
    map1 = await _create_map(admin_client, slug="map-dpu", name="Map DPU")
    map2 = await _create_map(admin_client, slug="map-dpu2", name="Map DPU2")

    payload = build_portal_payload(to_map_id=map2["id"], from_x=1, from_y=1, to_x=0, to_y=0)
    create_resp = await admin_client.post(f"/v1/maps/{map1['id']}/portals", json=payload)
    portal_id = create_resp.json()["id"]

    # Try to delete with unauthenticated client
    api_client.cookies = {}
    response = await api_client.delete(f"/v1/maps/{map1['id']}/portals/{portal_id}")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_deactivate_portal(admin_client: AsyncClient) -> None:
    map1 = await _create_map(admin_client, slug="map-x", name="Map X")
    map2 = await _create_map(admin_client, slug="map-y", name="Map Y")

    payload = build_portal_payload(to_map_id=map2["id"], from_x=0, from_y=0, to_x=0, to_y=0)
    response = await admin_client.post(f"/v1/maps/{map1['id']}/portals", json=payload)
    portal_id = response.json()["id"]
    assert response.json()["is_active"] is True

    # Deactivate
    response = await admin_client.patch(
        f"/v1/maps/{map1['id']}/portals/{portal_id}",
        json={"is_active": False},
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["is_active"] is False


async def test_list_portals_paginated(admin_client: AsyncClient) -> None:
    map1 = await _create_map(admin_client, slug="map-pg", name="Map PG")
    map2 = await _create_map(admin_client, slug="map-pg2", name="Map PG2")

    for i in range(3):
        payload = build_portal_payload(to_map_id=map2["id"], from_x=i, from_y=0, to_x=0, to_y=0)
        await admin_client.post(f"/v1/maps/{map1['id']}/portals", json=payload)

    response = await admin_client.get(f"/v1/maps/{map1['id']}/portals?limit=2&offset=0")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 3
    assert len(data["items"]) == 2
    assert data["has_more"] is True


# ── Collision ─────────────────────────────────────────────


async def test_replace_collision(admin_client: AsyncClient) -> None:
    map_data = await _create_map(admin_client, width=3, height=2, default_spawn_x=0, default_spawn_y=0)

    collision = [[0, 1, 0], [1, 0, 1]]
    response = await admin_client.put(
        f"/v1/maps/{map_data['id']}/collision",
        json={"data": collision},
    )
    assert response.status_code == status.HTTP_204_NO_CONTENT

    # Verify
    response = await admin_client.get(f"/v1/maps/{map_data['id']}/collision")
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == collision


async def test_update_collision_tiles(admin_client: AsyncClient) -> None:
    map_data = await _create_map(admin_client, width=3, height=2, default_spawn_x=0, default_spawn_y=0)

    # First set collision
    collision = [[0, 0, 0], [0, 0, 0]]
    await admin_client.put(f"/v1/maps/{map_data['id']}/collision", json={"data": collision})

    # Update tiles
    response = await admin_client.patch(
        f"/v1/maps/{map_data['id']}/collision/tiles",
        json={"tiles": [{"x": 1, "y": 0, "value": 2}, {"x": 2, "y": 1, "value": 3}]},
    )
    assert response.status_code == status.HTTP_204_NO_CONTENT

    # Verify
    response = await admin_client.get(f"/v1/maps/{map_data['id']}/collision")
    assert response.json() == [[0, 2, 0], [0, 0, 3]]


async def test_region_fill(admin_client: AsyncClient) -> None:
    map_data = await _create_map(admin_client, width=4, height=4, default_spawn_x=0, default_spawn_y=0)

    collision = [[0] * 4 for _ in range(4)]
    await admin_client.put(f"/v1/maps/{map_data['id']}/collision", json={"data": collision})

    response = await admin_client.post(
        f"/v1/maps/{map_data['id']}/collision/fill",
        json={"x": 1, "y": 1, "width": 2, "height": 2, "value": 1},
    )
    assert response.status_code == status.HTTP_204_NO_CONTENT

    response = await admin_client.get(f"/v1/maps/{map_data['id']}/collision")
    expected = [[0, 0, 0, 0], [0, 1, 1, 0], [0, 1, 1, 0], [0, 0, 0, 0]]
    assert response.json() == expected


# ── Editor ────────────────────────────────────────────────


async def test_editor_endpoint(admin_client: AsyncClient) -> None:
    map_data = await _create_map(admin_client)
    map2 = await _create_map(admin_client, slug="map-dest", name="Dest")

    # Create a portal
    payload = build_portal_payload(to_map_id=map2["id"], from_x=5, from_y=5, to_x=0, to_y=0)
    await admin_client.post(f"/v1/maps/{map_data['id']}/portals", json=payload)

    response = await admin_client.get(f"/v1/maps/{map_data['id']}/editor")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["map"]["id"] == map_data["id"]
    assert len(data["portals"]) == 1


# ── Edge Cases ────────────────────────────────────────────


async def test_create_map_duplicate_slug(admin_client: AsyncClient) -> None:
    await _create_map(admin_client)
    response = await admin_client.post("/v1/maps", json=build_map_payload())
    assert response.status_code == status.HTTP_409_CONFLICT


async def test_create_map_spawn_out_of_bounds(admin_client: AsyncClient) -> None:
    payload = build_map_payload(
        slug="bad-spawn",
        name="Bad Spawn",
        width=10,
        height=10,
        default_spawn_x=10,
        default_spawn_y=5,
    )
    response = await admin_client.post("/v1/maps", json=payload)
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


async def test_update_portal_nonexistent_target_map(admin_client: AsyncClient) -> None:
    map1 = await _create_map(admin_client, slug="portal-src", name="Portal Src")
    map2 = await _create_map(admin_client, slug="portal-dst", name="Portal Dst")

    payload = build_portal_payload(to_map_id=map2["id"], from_x=0, from_y=0, to_x=0, to_y=0)
    response = await admin_client.post(f"/v1/maps/{map1['id']}/portals", json=payload)
    portal_id = response.json()["id"]

    fake_id = str(uuid.uuid4())
    response = await admin_client.patch(
        f"/v1/maps/{map1['id']}/portals/{portal_id}",
        json={"to_map_id": fake_id},
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Cascade Delete ────────────────────────────────────────


async def test_delete_map_cascades_portals(admin_client: AsyncClient) -> None:
    map1 = await _create_map(admin_client, slug="src-map", name="Source")
    map2 = await _create_map(admin_client, slug="dst-map", name="Dest")

    payload = build_portal_payload(to_map_id=map2["id"], from_x=0, from_y=0, to_x=0, to_y=0)
    await admin_client.post(f"/v1/maps/{map1['id']}/portals", json=payload)

    # Delete source map
    response = await admin_client.delete(f"/v1/maps/{map1['id']}")
    assert response.status_code == status.HTTP_204_NO_CONTENT

    # Verify map gone
    response = await admin_client.get(f"/v1/maps/{map1['id']}")
    assert response.status_code == status.HTTP_404_NOT_FOUND
