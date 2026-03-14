import uuid
from typing import TYPE_CHECKING

import pytest
from fastapi import status

from src.modules.auth.models import Permission, Role, RolePermission, User, UserRole
from src.modules.characters.models import PlayerCharacter
from src.modules.creature_species.constants import CreatureType, LearnMethod
from src.modules.creature_species.models import CreatureSpecies, Move, SpeciesLearnset
from src.modules.player_creatures.constants import UnlockedMoveStatus
from src.modules.player_creatures.models import (
    CreatureBreedingInfo,
    CreatureMove,
    CreatureUnlockedMove,
    PlayerCreature,
)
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


async def _create_species(session: "AsyncSession") -> CreatureSpecies:
    species = CreatureSpecies(
        id=uuid.uuid4(),
        slug=f"species-{uuid.uuid4().hex[:8]}",
        name="TestSpecies",
        tokedex_number=int(uuid.uuid4().int % 90000) + 10000,
        base_hp=45,
        base_attack=49,
        base_defense=49,
        base_special_attack=65,
        base_special_defense=65,
        base_speed=45,
        base_experience_yield=64,
        primary_type=CreatureType.GRASS,
    )
    session.add(species)
    await session.flush()
    return species


async def _create_move(session: "AsyncSession", *, slug: str | None = None, pp: int = 15) -> Move:
    move = Move(
        id=uuid.uuid4(),
        slug=slug or f"move-{uuid.uuid4().hex[:8]}",
        name="TestMove",
        description="A test move",
        move_type=CreatureType.FIRE,
        category="special",
        power=60,
        accuracy=100,
        pp=pp,
    )
    session.add(move)
    await session.flush()
    return move


async def _create_character(session: "AsyncSession", user: User) -> PlayerCharacter:
    char = PlayerCharacter(
        id=uuid.uuid4(),
        user_id=user.id,
        display_name=f"hero-{uuid.uuid4().hex[:8]}",
    )
    session.add(char)
    await session.flush()
    return char


async def _create_creature(
    session: "AsyncSession",
    character: PlayerCharacter,
    species: CreatureSpecies,
    *,
    level: int = 10,
) -> PlayerCreature:
    creature = PlayerCreature(
        id=uuid.uuid4(),
        owner_character_id=character.id,
        species_id=species.id,
        level=level,
        current_hp=20,
        max_hp=20,
        attack=12,
        defense=12,
        special_attack=14,
        special_defense=14,
        speed=12,
    )
    session.add(creature)
    await session.flush()

    breeding_info = CreatureBreedingInfo(creature_id=creature.id, generation=0)
    session.add(breeding_info)
    await session.flush()

    return creature


async def _add_learnset_entry(
    session: "AsyncSession",
    species: CreatureSpecies,
    move: Move,
    *,
    learn_method: LearnMethod = LearnMethod.LEVEL_UP,
    level_required: int | None = 1,
) -> SpeciesLearnset:
    entry = SpeciesLearnset(
        id=uuid.uuid4(),
        species_id=species.id,
        move_id=move.id,
        learn_method=learn_method,
        level_required=level_required,
    )
    session.add(entry)
    await session.flush()
    return entry


async def _unlock_move(
    session: "AsyncSession",
    creature: PlayerCreature,
    move: Move,
    *,
    level: int = 1,
) -> CreatureUnlockedMove:
    unlocked = CreatureUnlockedMove(
        id=uuid.uuid4(),
        creature_id=creature.id,
        move_id=move.id,
        status=UnlockedMoveStatus.UNLOCKED,
        unlocked_at_level=level,
    )
    session.add(unlocked)
    await session.flush()
    return unlocked


async def _equip_move(
    session: "AsyncSession",
    creature: PlayerCreature,
    move: Move,
    *,
    slot: int = 0,
    current_pp: int | None = None,
) -> CreatureMove:
    pp = current_pp if current_pp is not None else move.pp
    creature_move = CreatureMove(
        id=uuid.uuid4(),
        creature_id=creature.id,
        move_id=move.id,
        slot=slot,
        current_pp=pp,
        max_pp=move.pp,
    )
    session.add(creature_move)
    await session.flush()
    return creature_move


@pytest.fixture(autouse=True)
async def _seed_player_role(session: "AsyncSession") -> None:
    role = Role(id=uuid.uuid4(), slug="player", name="Player")
    session.add(role)
    await session.flush()


# ── GET /player-creatures/{id}/moves ────────────────────


async def test_get_creature_moves_empty(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char, species)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.get(f"/v1/player-creatures/{creature.id}/moves")
    assert resp.status_code == status.HTTP_200_OK
    assert resp.json() == []


async def test_get_creature_moves_with_equipped(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char, species)
    move = await _create_move(session)
    await _equip_move(session, creature, move, slot=0)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.get(f"/v1/player-creatures/{creature.id}/moves")
    assert resp.status_code == status.HTTP_200_OK
    moves = resp.json()
    assert len(moves) == 1
    assert moves[0]["move_id"] == str(move.id)
    assert moves[0]["slot"] == 0
    assert moves[0]["current_pp"] == move.pp


async def test_get_creature_moves_not_owned(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    await _create_character(session, user)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.get(f"/v1/player-creatures/{uuid.uuid4()}/moves")
    assert resp.status_code == status.HTTP_404_NOT_FOUND


async def test_get_creature_moves_no_auth(api_client: "AsyncClient") -> None:
    api_client.cookies = {}
    resp = await api_client.get(f"/v1/player-creatures/{uuid.uuid4()}/moves")
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── GET /player-creatures/{id}/moves/available ──────────


async def test_get_available_moves_empty(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char, species)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.get(f"/v1/player-creatures/{creature.id}/moves/available")
    assert resp.status_code == status.HTTP_200_OK
    assert resp.json() == []


async def test_get_available_moves_with_unlocked(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char, species)
    move = await _create_move(session)
    await _unlock_move(session, creature, move)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.get(f"/v1/player-creatures/{creature.id}/moves/available")
    assert resp.status_code == status.HTTP_200_OK
    available = resp.json()
    assert len(available) == 1
    assert available[0]["move_id"] == str(move.id)
    assert available[0]["status"] == "unlocked"


# ── POST /player-creatures/{id}/moves/learn ─────────────


async def test_learn_move(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char, species)
    move = await _create_move(session, pp=20)
    await _add_learnset_entry(session, species, move)
    await _unlock_move(session, creature, move)
    creature_id = str(creature.id)
    move_id = str(move.id)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.post(
        f"/v1/player-creatures/{creature_id}/moves/learn",
        json={"move_id": move_id, "slot": 0},
    )
    assert resp.status_code == status.HTTP_201_CREATED
    data = resp.json()
    assert data["creature_id"] == creature_id
    assert data["move_id"] == move_id
    assert data["slot"] == 0
    assert data["current_pp"] == 20
    assert data["max_pp"] == 20


async def test_learn_move_not_unlocked(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char, species)
    move = await _create_move(session)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.post(
        f"/v1/player-creatures/{creature.id}/moves/learn",
        json={"move_id": str(move.id), "slot": 0},
    )
    assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


async def test_learn_move_already_equipped(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char, species)
    move = await _create_move(session)
    await _unlock_move(session, creature, move)
    await _equip_move(session, creature, move, slot=0)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.post(
        f"/v1/player-creatures/{creature.id}/moves/learn",
        json={"move_id": str(move.id), "slot": 1},
    )
    assert resp.status_code == status.HTTP_409_CONFLICT


async def test_learn_move_replaces_slot(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char, species)

    move_old = await _create_move(session, slug="old-move")
    move_new = await _create_move(session, slug="new-move", pp=25)

    await _unlock_move(session, creature, move_old)
    await _unlock_move(session, creature, move_new)
    await _equip_move(session, creature, move_old, slot=0)
    creature_id = str(creature.id)
    move_new_id = str(move_new.id)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.post(
        f"/v1/player-creatures/{creature_id}/moves/learn",
        json={"move_id": move_new_id, "slot": 0},
    )
    assert resp.status_code == status.HTTP_201_CREATED
    assert resp.json()["move_id"] == move_new_id
    assert resp.json()["slot"] == 0

    # Verify old move is gone and new one is in slot 0
    moves_resp = await api_client.get(f"/v1/player-creatures/{creature_id}/moves")
    assert moves_resp.status_code == status.HTTP_200_OK
    moves = moves_resp.json()
    assert len(moves) == 1
    assert moves[0]["move_id"] == move_new_id


async def test_learn_move_no_auth(api_client: "AsyncClient") -> None:
    api_client.cookies = {}
    resp = await api_client.post(
        f"/v1/player-creatures/{uuid.uuid4()}/moves/learn",
        json={"move_id": str(uuid.uuid4()), "slot": 0},
    )
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── DELETE /player-creatures/{id}/moves/{slot} ──────────


async def test_forget_move(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char, species)
    move = await _create_move(session)
    await _equip_move(session, creature, move, slot=2)
    creature_id = str(creature.id)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.delete(f"/v1/player-creatures/{creature_id}/moves/2")
    assert resp.status_code == status.HTTP_204_NO_CONTENT

    # Verify slot is empty
    moves_resp = await api_client.get(f"/v1/player-creatures/{creature_id}/moves")
    assert moves_resp.status_code == status.HTTP_200_OK
    assert len(moves_resp.json()) == 0


async def test_forget_move_empty_slot(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char, species)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.delete(f"/v1/player-creatures/{creature.id}/moves/0")
    assert resp.status_code == status.HTTP_404_NOT_FOUND


async def test_forget_move_no_auth(api_client: "AsyncClient") -> None:
    api_client.cookies = {}
    resp = await api_client.delete(f"/v1/player-creatures/{uuid.uuid4()}/moves/0")
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── POST /player-creatures/{id}/moves/restore-pp ────────


async def test_restore_pp(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char, species)
    move = await _create_move(session, pp=20)
    await _equip_move(session, creature, move, slot=0, current_pp=5)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.post(f"/v1/player-creatures/{creature.id}/moves/restore-pp")
    assert resp.status_code == status.HTTP_200_OK
    moves = resp.json()
    assert len(moves) == 1
    assert moves[0]["current_pp"] == moves[0]["max_pp"]


async def test_restore_pp_no_moves(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char, species)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.post(f"/v1/player-creatures/{creature.id}/moves/restore-pp")
    assert resp.status_code == status.HTTP_200_OK
    assert resp.json() == []


async def test_restore_pp_not_owned(api_client: "AsyncClient", session: "AsyncSession") -> None:
    user, perms = await _create_user_with_permissions(
        session,
        permission_slugs=[],
        role_slug=f"pcm_user_{uuid.uuid4().hex[:8]}",
        public_key=uuid.uuid4().hex[:64],
    )
    await _create_character(session, user)
    api_client.cookies = _auth_cookies(user.id, perms)

    resp = await api_client.post(f"/v1/player-creatures/{uuid.uuid4()}/moves/restore-pp")
    assert resp.status_code == status.HTTP_404_NOT_FOUND


async def test_restore_pp_no_auth(api_client: "AsyncClient") -> None:
    api_client.cookies = {}
    resp = await api_client.post(f"/v1/player-creatures/{uuid.uuid4()}/moves/restore-pp")
    assert resp.status_code == status.HTTP_401_UNAUTHORIZED
