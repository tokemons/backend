import uuid
from typing import TYPE_CHECKING

import pytest
from fastapi import status

from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from src.modules.maps.models import Map
from tests.factories.npcs import build_npc_payload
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


async def _create_map(session: "AsyncSession") -> uuid.UUID:
    map_id = uuid.uuid4()
    m = Map(
        id=map_id,
        slug=f"test-map-{uuid.uuid4().hex[:8]}",
        name="Test Map",
        tiled_map_path="maps/test.tmx",
        width=20,
        height=20,
    )
    session.add(m)
    await session.flush()
    return map_id


@pytest.fixture(autouse=True)
async def _seed_player_role(session: "AsyncSession") -> None:
    role = Role(id=uuid.uuid4(), slug="player", name="Player")
    session.add(role)
    await session.flush()


# ── Admin CRUD ────────────────────────────────────────────


async def test_create_npc_admin(api_client: "AsyncClient", session: "AsyncSession") -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["npcs.create"],
        role_slug="npcs_create_admin",
        public_key="n1" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    test_map = await _create_map(session)

    payload = build_npc_payload(map_id=str(test_map), slug="officer-jenny")
    response = await api_client.post("/v1/npcs/admin", json=payload)
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["slug"] == "officer-jenny"
    assert data["map_id"] == str(test_map)
    assert "id" in data


async def test_update_npc_admin(api_client: "AsyncClient", session: "AsyncSession") -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["npcs.create", "npcs.update"],
        role_slug="npcs_update_admin",
        public_key="n2" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    test_map = await _create_map(session)

    payload = build_npc_payload(map_id=str(test_map), slug="npc-upd")
    create_resp = await api_client.post("/v1/npcs/admin", json=payload)
    npc_id = create_resp.json()["id"]

    update_payload = {**payload, "name": "Updated NPC", "x": 10, "y": 15}
    response = await api_client.put(f"/v1/npcs/admin/{npc_id}", json=update_payload)
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["name"] == "Updated NPC"
    assert response.json()["x"] == 10


async def test_delete_npc_admin(api_client: "AsyncClient", session: "AsyncSession") -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["npcs.create", "npcs.delete"],
        role_slug="npcs_delete_admin",
        public_key="n3" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    test_map = await _create_map(session)

    payload = build_npc_payload(map_id=str(test_map), slug="npc-del")
    create_resp = await api_client.post("/v1/npcs/admin", json=payload)
    npc_id = create_resp.json()["id"]

    response = await api_client.delete(f"/v1/npcs/admin/{npc_id}")
    assert response.status_code == status.HTTP_204_NO_CONTENT

    api_client.cookies = {}
    get_resp = await api_client.get(f"/v1/npcs/{npc_id}")
    assert get_resp.status_code == status.HTTP_404_NOT_FOUND


async def test_admin_list_map_npcs(api_client: "AsyncClient", session: "AsyncSession") -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["npcs.create"],
        role_slug="npcs_list_admin",
        public_key="n4" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    test_map = await _create_map(session)

    # Create active and inactive NPCs
    for i, active in enumerate([True, False]):
        payload = build_npc_payload(
            map_id=str(test_map),
            slug=f"npc-list-{i}",
            is_active=active,
            x=i,
        )
        await api_client.post("/v1/npcs/admin", json=payload)

    response = await api_client.get(f"/v1/npcs/admin/map/{test_map}")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 2  # Admin sees both active and inactive


# ── Auth checks ───────────────────────────────────────────


async def test_create_npc_unauthorized(api_client: "AsyncClient", session: "AsyncSession") -> None:
    api_client.cookies = {}
    test_map = await _create_map(session)
    payload = build_npc_payload(map_id=str(test_map))
    response = await api_client.post("/v1/npcs/admin", json=payload)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_create_npc_forbidden(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="noperm_npcs",
        public_key="n5" * 32,
    )
    api_client.cookies = _auth_cookies(user.id, perms)
    test_map = await _create_map(session)

    payload = build_npc_payload(map_id=str(test_map))
    response = await api_client.post("/v1/npcs/admin", json=payload)
    assert response.status_code == status.HTTP_403_FORBIDDEN


# ── Public Read ───────────────────────────────────────────


async def test_list_active_npcs_public(api_client: "AsyncClient", session: "AsyncSession") -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["npcs.create"],
        role_slug="npcs_public_admin",
        public_key="n6" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    test_map = await _create_map(session)

    # Create one active and one inactive NPC
    await api_client.post(
        "/v1/npcs/admin",
        json=build_npc_payload(
            map_id=str(test_map),
            slug="active-npc",
            is_active=True,
            x=1,
        ),
    )
    await api_client.post(
        "/v1/npcs/admin",
        json=build_npc_payload(
            map_id=str(test_map),
            slug="inactive-npc",
            is_active=False,
            x=2,
        ),
    )

    api_client.cookies = {}
    response = await api_client.get(f"/v1/npcs/map/{test_map}")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 1  # Only active


async def test_get_npc_by_id_public(api_client: "AsyncClient", session: "AsyncSession") -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["npcs.create"],
        role_slug="npcs_getid_admin",
        public_key="n7" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    test_map = await _create_map(session)

    payload = build_npc_payload(map_id=str(test_map), slug="npc-getid")
    create_resp = await api_client.post("/v1/npcs/admin", json=payload)
    npc_id = create_resp.json()["id"]

    api_client.cookies = {}
    response = await api_client.get(f"/v1/npcs/{npc_id}")
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["slug"] == "npc-getid"


async def test_get_npc_by_slug_public(api_client: "AsyncClient", session: "AsyncSession") -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["npcs.create"],
        role_slug="npcs_slug_admin",
        public_key="n8" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    test_map = await _create_map(session)

    await api_client.post(
        "/v1/npcs/admin",
        json=build_npc_payload(
            map_id=str(test_map),
            slug="npc-slug-test",
        ),
    )

    api_client.cookies = {}
    response = await api_client.get("/v1/npcs/slug/npc-slug-test")
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["slug"] == "npc-slug-test"


# ── Dialogue ─────────────────────────────────────────────


async def test_dialogue_upsert_and_navigate(api_client: "AsyncClient", session: "AsyncSession") -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["npcs.create", "npcs.dialogue.manage"],
        role_slug="npcs_dialogue_admin",
        public_key="n9" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)
    test_map = await _create_map(session)

    # Create NPC
    payload = build_npc_payload(map_id=str(test_map), slug="npc-dialogue")
    create_resp = await api_client.post("/v1/npcs/admin", json=payload)
    npc_id = create_resp.json()["id"]

    # Upsert dialogue tree
    tree_payload = {
        "nodes": [
            {
                "node_key": "greeting",
                "text": "Hello, traveler!",
                "is_root": True,
                "sort_order": 0,
                "choices": [
                    {"to_node_key": "quest-info", "label": "Tell me about quests", "sort_order": 0},
                    {"to_node_key": None, "label": "Goodbye", "sort_order": 1},
                ],
            },
            {
                "node_key": "quest-info",
                "text": "There are many quests to complete!",
                "is_root": False,
                "sort_order": 1,
                "choices": [
                    {"to_node_key": None, "label": "Thanks!", "sort_order": 0},
                ],
            },
        ],
    }
    tree_resp = await api_client.post(f"/v1/npcs/admin/{npc_id}/dialogue", json=tree_payload)
    assert tree_resp.status_code == status.HTTP_201_CREATED
    tree_data = tree_resp.json()
    assert len(tree_data["nodes"]) == 2

    # Admin get dialogue tree
    admin_tree_resp = await api_client.get(f"/v1/npcs/admin/{npc_id}/dialogue")
    assert admin_tree_resp.status_code == status.HTTP_200_OK
    assert len(admin_tree_resp.json()["nodes"]) == 2

    # Player navigates dialogue: get root
    root_resp = await api_client.get(f"/v1/npcs/{npc_id}/dialogue")
    assert root_resp.status_code == status.HTTP_200_OK
    root_data = root_resp.json()
    assert root_data["node_key"] == "greeting"
    assert len(root_data["choices"]) == 2

    # Player chooses an option
    choose_resp = await api_client.post(f"/v1/npcs/{npc_id}/dialogue/quest-info/choose")
    assert choose_resp.status_code == status.HTTP_200_OK
    choose_data = choose_resp.json()
    assert choose_data["node_key"] == "quest-info"
    assert choose_data["text"] == "There are many quests to complete!"
