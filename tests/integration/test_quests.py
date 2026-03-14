import uuid
from typing import TYPE_CHECKING

import pytest
from fastapi import status

from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from src.modules.characters.models import PlayerCharacter
from src.modules.maps.models import Map
from src.modules.quests.models import QuestStep, QuestTemplate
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


async def _create_quest_template(
    session: "AsyncSession",
    *,
    slug: str = "test-quest",
    name: str = "Test Quest",
    is_active: bool = True,
    quest_type: str = "one_time",
    is_hidden: bool = False,
) -> QuestTemplate:
    template = QuestTemplate(
        id=uuid.uuid4(),
        slug=slug,
        name=name,
        description="A test quest",
        short_description="Short desc",
        quest_type=quest_type,
        is_active=is_active,
        is_hidden=is_hidden,
    )
    session.add(template)
    await session.flush()
    return template


async def _create_quest_step(
    session: "AsyncSession",
    quest_id: uuid.UUID,
    *,
    step_order: int = 0,
    trigger_event_type: str = "npc_talk",
    is_optional: bool = False,
) -> QuestStep:
    step = QuestStep(
        id=uuid.uuid4(),
        quest_id=quest_id,
        step_order=step_order,
        description=f"Step {step_order}",
        trigger_event_type=trigger_event_type,
        trigger_conditions={},
        required_count=1,
        is_optional=is_optional,
    )
    session.add(step)
    await session.flush()
    return step


async def _create_character(
    session: "AsyncSession",
    user_id: uuid.UUID,
    *,
    map_id: uuid.UUID | None = None,
) -> PlayerCharacter:
    character = PlayerCharacter(
        id=uuid.uuid4(),
        user_id=user_id,
        display_name=f"Hero-{uuid.uuid4().hex[:8]}",
        current_map_id=map_id,
        x=5,
        y=5,
    )
    session.add(character)
    await session.flush()
    return character


@pytest.fixture(autouse=True)
async def _seed_player_role(session: "AsyncSession") -> None:
    role = Role(id=uuid.uuid4(), slug="player", name="Player")
    session.add(role)
    await session.flush()


# ── Admin: Create Template ───────────────────────────────


async def test_create_quest_template(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["quests.create"],
        role_slug="quests_create_admin",
        public_key="q1" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    payload = {
        "slug": "first-quest",
        "name": "First Quest",
        "description": "Your first quest",
        "short_description": "Do something",
        "quest_type": "one_time",
    }
    response = await api_client.post("/v1/quests/admin/templates", json=payload)
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["slug"] == "first-quest"
    assert data["name"] == "First Quest"
    assert data["quest_type"] == "one_time"
    assert "id" in data


async def test_create_quest_template_duplicate_slug(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["quests.create"],
        role_slug="quests_dup_admin",
        public_key="q2" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    payload = {
        "slug": "dup-quest",
        "name": "Dup Quest",
    }
    resp1 = await api_client.post("/v1/quests/admin/templates", json=payload)
    assert resp1.status_code == status.HTTP_201_CREATED

    resp2 = await api_client.post("/v1/quests/admin/templates", json=payload)
    assert resp2.status_code == status.HTTP_409_CONFLICT


async def test_create_quest_template_unauthorized(
    api_client: "AsyncClient",
) -> None:
    api_client.cookies = {}
    payload = {"slug": "unauthorized-quest", "name": "Unauthorized"}
    response = await api_client.post("/v1/quests/admin/templates", json=payload)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_create_quest_template_forbidden(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="noperm_quests",
        public_key="q3" * 32,
    )
    api_client.cookies = _auth_cookies(user.id, perms)

    payload = {"slug": "forbidden-quest", "name": "Forbidden"}
    response = await api_client.post("/v1/quests/admin/templates", json=payload)
    assert response.status_code == status.HTTP_403_FORBIDDEN


# ── Admin: Update Template ───────────────────────────────


async def test_update_quest_template(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["quests.create", "quests.update"],
        role_slug="quests_upd_admin",
        public_key="q4" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    create_payload = {"slug": "upd-quest", "name": "Original Name"}
    create_resp = await api_client.post("/v1/quests/admin/templates", json=create_payload)
    quest_id = create_resp.json()["id"]

    update_payload = {"name": "Updated Name", "description": "Updated description"}
    response = await api_client.put(f"/v1/quests/admin/templates/{quest_id}", json=update_payload)
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["name"] == "Updated Name"
    assert response.json()["description"] == "Updated description"


async def test_update_quest_template_not_found(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["quests.update"],
        role_slug="quests_upd_nf_admin",
        public_key="q5" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    fake_id = str(uuid.uuid4())
    response = await api_client.put(
        f"/v1/quests/admin/templates/{fake_id}",
        json={"name": "Nope"},
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Admin: Delete Template ───────────────────────────────


async def test_delete_quest_template(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["quests.create", "quests.delete"],
        role_slug="quests_del_admin",
        public_key="q6" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    create_resp = await api_client.post(
        "/v1/quests/admin/templates",
        json={"slug": "del-quest", "name": "Delete Me"},
    )
    quest_id = create_resp.json()["id"]

    response = await api_client.delete(f"/v1/quests/admin/templates/{quest_id}")
    assert response.status_code == status.HTTP_204_NO_CONTENT

    # Verify gone via public endpoint
    api_client.cookies = {}
    get_resp = await api_client.get(f"/v1/quests/templates/{quest_id}")
    assert get_resp.status_code == status.HTTP_404_NOT_FOUND


# ── Admin: Add Step ──────────────────────────────────────


async def test_add_quest_step(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["quests.create"],
        role_slug="quests_step_admin",
        public_key="q7" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    create_resp = await api_client.post(
        "/v1/quests/admin/templates",
        json={"slug": "step-quest", "name": "Step Quest"},
    )
    quest_id = create_resp.json()["id"]

    step_payload = {
        "step_order": 1,
        "description": "Talk to the NPC",
        "trigger_event_type": "npc_talk",
        "trigger_conditions": {},
        "required_count": 1,
    }
    response = await api_client.post(
        f"/v1/quests/admin/templates/{quest_id}/steps",
        json=step_payload,
    )
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["description"] == "Talk to the NPC"
    assert data["quest_id"] == quest_id
    assert data["trigger_event_type"] == "npc_talk"


async def test_add_quest_step_not_found_template(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["quests.create"],
        role_slug="quests_step_nf_admin",
        public_key="q8" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    fake_id = str(uuid.uuid4())
    step_payload = {
        "description": "Talk to the NPC",
        "trigger_event_type": "npc_talk",
    }
    response = await api_client.post(
        f"/v1/quests/admin/templates/{fake_id}/steps",
        json=step_payload,
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Admin: Add Reward ────────────────────────────────────


async def test_add_quest_reward_currency(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    admin, perms = await _create_user_with_permissions(
        session,
        permission_slugs=["quests.create"],
        role_slug="quests_reward_admin",
        public_key="q9" * 32,
    )
    api_client.cookies = _auth_cookies(admin.id, perms)

    create_resp = await api_client.post(
        "/v1/quests/admin/templates",
        json={"slug": "reward-quest", "name": "Reward Quest"},
    )
    quest_id = create_resp.json()["id"]

    reward_payload = {
        "reward_type": "currency",
        "currency_code": "GOLD",
        "currency_amount": 100,
    }
    response = await api_client.post(
        f"/v1/quests/admin/templates/{quest_id}/rewards",
        json=reward_payload,
    )
    assert response.status_code == status.HTTP_201_CREATED
    data = response.json()
    assert data["reward_type"] == "currency"
    assert data["currency_code"] == "GOLD"
    assert data["currency_amount"] == 100
    assert data["quest_id"] == quest_id


# ── Public: List Templates ───────────────────────────────


async def test_list_quest_templates_public(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    await _create_quest_template(session, slug="pub-quest-1", name="Quest 1")
    await _create_quest_template(session, slug="pub-quest-2", name="Quest 2")
    await _create_quest_template(session, slug="inactive-quest", name="Inactive", is_active=False)

    response = await api_client.get("/v1/quests/templates")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 2  # Only active templates
    assert len(data["items"]) == 2
    assert "has_more" in data


async def test_list_quest_templates_pagination(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    for i in range(5):
        await _create_quest_template(session, slug=f"pag-quest-{i}", name=f"Quest {i}")

    response = await api_client.get("/v1/quests/templates?limit=2&offset=0")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["total"] == 5
    assert len(data["items"]) == 2
    assert data["has_more"] is True


# ── Public: Get Template by ID ───────────────────────────


async def test_get_quest_template_by_id(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    template = await _create_quest_template(session, slug="get-quest", name="Get Quest")

    response = await api_client.get(f"/v1/quests/templates/{template.id}")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["slug"] == "get-quest"
    assert data["name"] == "Get Quest"
    assert "steps" in data
    assert "rewards" in data


async def test_get_quest_template_not_found(
    api_client: "AsyncClient",
) -> None:
    fake_id = str(uuid.uuid4())
    response = await api_client.get(f"/v1/quests/templates/{fake_id}")
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Public: Get Template by Slug ─────────────────────────


async def test_get_quest_template_by_slug(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    await _create_quest_template(session, slug="slug-quest", name="Slug Quest")

    response = await api_client.get("/v1/quests/templates/slug/slug-quest")
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["slug"] == "slug-quest"


async def test_get_quest_template_by_slug_not_found(
    api_client: "AsyncClient",
) -> None:
    response = await api_client.get("/v1/quests/templates/slug/nonexistent")
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Public: Quests by NPC ────────────────────────────────


async def test_get_quests_by_npc(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    from src.modules.npcs.models import NPC

    map_id = await _create_map(session)
    npc = NPC(
        id=uuid.uuid4(),
        slug=f"quest-npc-{uuid.uuid4().hex[:8]}",
        name="Quest NPC",
        map_id=map_id,
        x=5,
        y=5,
    )
    session.add(npc)
    await session.flush()

    await _create_quest_template(session, slug="npc-quest-1", name="NPC Quest 1")
    t2 = await _create_quest_template(session, slug="npc-quest-2", name="NPC Quest 2")
    # Assign NPC to one quest
    t2.quest_giver_npc_id = npc.id
    await session.flush()

    response = await api_client.get(f"/v1/quests/npc/{npc.id}")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert len(data) == 1
    assert data[0]["slug"] == "npc-quest-2"


async def test_get_quests_by_npc_empty(
    api_client: "AsyncClient",
) -> None:
    fake_npc_id = str(uuid.uuid4())
    response = await api_client.get(f"/v1/quests/npc/{fake_npc_id}")
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == []


# ── Player: Available Quests ─────────────────────────────


async def test_get_available_quests(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_avail",
        public_key="pa" * 32,
    )
    await _create_character(session, user.id)

    await _create_quest_template(session, slug="avail-quest-1", name="Avail 1")
    await _create_quest_template(session, slug="avail-quest-2", name="Avail 2")
    await _create_quest_template(session, slug="hidden-quest", name="Hidden", is_hidden=True)

    api_client.cookies = _auth_cookies(user.id, perms)
    response = await api_client.get("/v1/quests/available")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    # Hidden quests should be filtered out
    slugs = [q["slug"] for q in data]
    assert "hidden-quest" not in slugs
    assert "avail-quest-1" in slugs
    assert "avail-quest-2" in slugs


async def test_get_available_quests_unauthenticated(
    api_client: "AsyncClient",
) -> None:
    api_client.cookies = {}
    response = await api_client.get("/v1/quests/available")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


# ── Player: Accept Quest ─────────────────────────────────


async def test_accept_quest(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_accept",
        public_key="pb" * 32,
    )
    await _create_character(session, user.id)

    template = await _create_quest_template(session, slug="accept-quest", name="Accept Me")
    template_id = template.id
    await _create_quest_step(session, template_id, step_order=0)

    api_client.cookies = _auth_cookies(user.id, perms)
    response = await api_client.post(f"/v1/quests/{template_id}/accept")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["quest_id"] == str(template_id)
    assert data["status"] == "in_progress"
    assert len(data["steps"]) == 1


async def test_accept_quest_already_in_progress(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_accept_dup",
        public_key="pc" * 32,
    )
    await _create_character(session, user.id)

    template = await _create_quest_template(session, slug="dup-accept-quest", name="Dup Accept")
    template_id = template.id
    await _create_quest_step(session, template_id, step_order=0)

    api_client.cookies = _auth_cookies(user.id, perms)
    resp1 = await api_client.post(f"/v1/quests/{template_id}/accept")
    assert resp1.status_code == status.HTTP_200_OK

    resp2 = await api_client.post(f"/v1/quests/{template_id}/accept")
    assert resp2.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


async def test_accept_quest_not_found(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_accept_nf",
        public_key="pd" * 32,
    )
    await _create_character(session, user.id)

    api_client.cookies = _auth_cookies(user.id, perms)
    fake_id = str(uuid.uuid4())
    response = await api_client.post(f"/v1/quests/{fake_id}/accept")
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Player: Active Quests ────────────────────────────────


async def test_get_active_quests(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_active",
        public_key="pe" * 32,
    )
    await _create_character(session, user.id)

    template = await _create_quest_template(session, slug="active-quest", name="Active Quest")
    template_id = template.id
    await _create_quest_step(session, template_id, step_order=0)

    api_client.cookies = _auth_cookies(user.id, perms)

    # Accept a quest first
    await api_client.post(f"/v1/quests/{template_id}/accept")

    response = await api_client.get("/v1/quests/active")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert len(data) == 1
    assert data[0]["quest_slug"] == "active-quest"
    assert data[0]["status"] == "in_progress"


async def test_get_active_quests_empty(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_active_empty",
        public_key="pf" * 32,
    )
    await _create_character(session, user.id)

    api_client.cookies = _auth_cookies(user.id, perms)
    response = await api_client.get("/v1/quests/active")
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == []


# ── Player: Quest Progress ───────────────────────────────


async def test_get_quest_progress(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_progress",
        public_key="pg" * 32,
    )
    await _create_character(session, user.id)

    template = await _create_quest_template(session, slug="progress-quest", name="Progress Quest")
    template_id = template.id
    await _create_quest_step(session, template_id, step_order=0)

    api_client.cookies = _auth_cookies(user.id, perms)
    await api_client.post(f"/v1/quests/{template_id}/accept")

    response = await api_client.get(f"/v1/quests/{template_id}/progress")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["quest_id"] == str(template_id)
    assert data["status"] == "in_progress"
    assert len(data["steps"]) == 1
    assert data["steps"][0]["current_count"] == 0
    assert data["steps"][0]["is_completed"] is False


async def test_get_quest_progress_not_accepted(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_progress_nf",
        public_key="ph" * 32,
    )
    await _create_character(session, user.id)

    template = await _create_quest_template(session, slug="not-accepted-quest", name="Not Accepted")

    api_client.cookies = _auth_cookies(user.id, perms)
    response = await api_client.get(f"/v1/quests/{template.id}/progress")
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Player: Abandon Quest ───────────────────────────────


async def test_abandon_quest(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_abandon",
        public_key="pi" * 32,
    )
    await _create_character(session, user.id)

    template = await _create_quest_template(session, slug="abandon-quest", name="Abandon Me")
    template_id = template.id
    await _create_quest_step(session, template_id, step_order=0)

    api_client.cookies = _auth_cookies(user.id, perms)
    await api_client.post(f"/v1/quests/{template_id}/accept")

    response = await api_client.post(f"/v1/quests/{template_id}/abandon")
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["detail"] == "Quest abandoned"


async def test_abandon_quest_not_in_progress(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_abandon_nf",
        public_key="pj" * 32,
    )
    await _create_character(session, user.id)

    template = await _create_quest_template(session, slug="abandon-nf-quest", name="Abandon NF")

    api_client.cookies = _auth_cookies(user.id, perms)
    response = await api_client.post(f"/v1/quests/{template.id}/abandon")
    assert response.status_code == status.HTTP_404_NOT_FOUND


# ── Player: Complete Quest ───────────────────────────────


async def test_complete_quest_with_all_steps_done(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_complete",
        public_key="pk" * 32,
    )
    await _create_character(session, user.id)

    template = await _create_quest_template(session, slug="complete-quest", name="Complete Me")
    template_id = template.id
    step = await _create_quest_step(session, template_id, step_order=0, is_optional=False)
    step_id = step.id

    api_client.cookies = _auth_cookies(user.id, perms)
    await api_client.post(f"/v1/quests/{template_id}/accept")

    # Manually mark the step as completed in the DB
    from sqlalchemy import select

    from src.modules.quests.models import PlayerQuestStep

    pqs_query = select(PlayerQuestStep).where(PlayerQuestStep.quest_step_id == step_id)
    result = await session.execute(pqs_query)
    player_step = result.scalar_one()
    player_step.is_completed = True
    player_step.current_count = 1
    await session.flush()

    response = await api_client.post(f"/v1/quests/{template_id}/complete")
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["quest_id"] == str(template_id)
    assert data["quest_slug"] == "complete-quest"
    assert "rewards_granted" in data


async def test_complete_quest_steps_not_done(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_complete_fail",
        public_key="pl" * 32,
    )
    await _create_character(session, user.id)

    template = await _create_quest_template(session, slug="incomplete-quest", name="Incomplete")
    template_id = template.id
    await _create_quest_step(session, template_id, step_order=0, is_optional=False)

    api_client.cookies = _auth_cookies(user.id, perms)
    await api_client.post(f"/v1/quests/{template_id}/accept")

    # Try to complete without finishing steps
    response = await api_client.post(f"/v1/quests/{template_id}/complete")
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


async def test_complete_quest_with_only_optional_steps(
    api_client: "AsyncClient",
    session: "AsyncSession",
) -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug="player_complete_opt",
        public_key="pm" * 32,
    )
    await _create_character(session, user.id)

    template = await _create_quest_template(session, slug="optional-quest", name="Optional Steps")
    template_id = template.id
    await _create_quest_step(session, template_id, step_order=0, is_optional=True)

    api_client.cookies = _auth_cookies(user.id, perms)
    await api_client.post(f"/v1/quests/{template_id}/accept")

    # Optional steps don't block completion
    response = await api_client.post(f"/v1/quests/{template_id}/complete")
    assert response.status_code == status.HTTP_200_OK
