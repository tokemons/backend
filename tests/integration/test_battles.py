"""Integration tests for battles router endpoints."""

import uuid
from typing import TYPE_CHECKING

import pytest
from fastapi import status

from src.modules.auth.models import User
from src.modules.battles.constants import BattleStatus, BattleType
from src.modules.battles.models import Battle, BattleTurn
from src.modules.battles.services.session_manager import battle_session_manager
from src.modules.characters.models import PlayerCharacter
from src.modules.creature_species.constants import CreatureType
from src.modules.creature_species.models import CreatureSpecies
from src.modules.player_creatures.models import PartySlot, PlayerCreature
from src.modules.wild_encounters.models import WildCreatureInstance
from tests.integration.conftest import create_jwt_service

if TYPE_CHECKING:
    from httpx import AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession


# ── Helpers ──────────────────────────────────────────────


def _auth_cookies(user_id: uuid.UUID) -> dict[str, str]:
    jwt_service = create_jwt_service()
    token = jwt_service.create_access_token(user_id, [])
    return {"access_token": token}


async def _create_user(session: "AsyncSession") -> User:
    user = User(id=uuid.uuid4(), wallet_addresses=[])
    session.add(user)
    await session.flush()
    return user


async def _create_species(session: "AsyncSession") -> CreatureSpecies:
    species = CreatureSpecies(
        id=uuid.uuid4(),
        slug=f"species-{uuid.uuid4().hex[:8]}",
        name="TestSpecies",
        tokedex_number=hash(uuid.uuid4()) % 9000 + 1000,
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
    current_hp: int = 20,
) -> PlayerCreature:
    creature = PlayerCreature(
        id=uuid.uuid4(),
        owner_character_id=character.id,
        species_id=species.id,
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
        max_hp=20,
        attack=12,
        defense=12,
        special_attack=14,
        special_defense=14,
        speed=12,
    )
    session.add(creature)
    await session.flush()
    return creature


async def _create_party_slot(
    session: "AsyncSession",
    character: PlayerCharacter,
    creature: PlayerCreature,
    slot: int = 0,
) -> PartySlot:
    party_slot = PartySlot(
        id=uuid.uuid4(),
        character_id=character.id,
        creature_id=creature.id,
        slot=slot,
    )
    session.add(party_slot)
    await session.flush()
    return party_slot


async def _create_wild_creature(
    session: "AsyncSession",
    species: CreatureSpecies,
) -> WildCreatureInstance:
    wild = WildCreatureInstance(
        id=uuid.uuid4(),
        species_id=species.id,
        level=5,
        current_hp=20,
        max_hp=20,
        attack=12,
        defense=12,
        special_attack=14,
        special_defense=14,
        speed=12,
    )
    session.add(wild)
    await session.flush()
    return wild


async def _setup_user_with_creature(
    session: "AsyncSession",
) -> tuple[User, PlayerCharacter, PlayerCreature]:
    """Create user, character, species, creature, and party slot."""
    user = await _create_user(session)
    char = await _create_character(session, user)
    species = await _create_species(session)
    creature = await _create_creature(session, char, species)
    await _create_party_slot(session, char, creature)
    return user, char, creature


async def _create_battle_record(
    session: "AsyncSession",
    initiator_char: PlayerCharacter,
    initiator_creature: PlayerCreature,
    opponent_creature_id: uuid.UUID,
    *,
    battle_status: BattleStatus = BattleStatus.FINISHED,
    battle_type: BattleType = BattleType.WILD,
    winner_character_id: uuid.UUID | None = None,
) -> Battle:
    battle = Battle(
        id=uuid.uuid4(),
        initiator_character_id=initiator_char.id,
        initiator_creature_id=initiator_creature.id,
        opponent_creature_id=opponent_creature_id,
        battle_type=battle_type,
        status=battle_status,
        winner_character_id=winner_character_id,
        total_turns=3,
    )
    session.add(battle)
    await session.flush()
    return battle


async def _create_battle_turn(
    session: "AsyncSession",
    battle: Battle,
    turn_number: int,
) -> BattleTurn:
    turn = BattleTurn(
        id=uuid.uuid4(),
        battle_id=battle.id,
        turn_number=turn_number,
        initiator_action="attack",
        opponent_action="attack",
        events=[],
    )
    session.add(turn)
    await session.flush()
    return turn


# ── Fixtures ─────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _clean_battle_sessions() -> None:
    """Ensure no stale sessions leak between tests."""
    battle_session_manager._sessions.clear()
    battle_session_manager._character_battles.clear()


# ── GET /v1/battles/history ──────────────────────────────


class TestBattleHistory:
    async def test_empty_history(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, _creature = await _setup_user_with_creature(session)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get("/v1/battles/history")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["items"] == []
        assert data["total"] == 0

    async def test_with_battles(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, char, creature = await _setup_user_with_creature(session)
        wild_species = await _create_species(session)
        wild = await _create_wild_creature(session, wild_species)
        await _create_battle_record(
            session,
            char,
            creature,
            wild.id,
            winner_character_id=char.id,
        )
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get("/v1/battles/history")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["total"] == 1
        assert len(data["items"]) == 1

    async def test_pagination(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, char, creature = await _setup_user_with_creature(session)
        wild_species = await _create_species(session)
        for _ in range(3):
            wild = await _create_wild_creature(session, wild_species)
            await _create_battle_record(session, char, creature, wild.id)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get("/v1/battles/history?limit=2&offset=0")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["total"] == 3
        assert len(data["items"]) == 2

    async def test_unauthenticated(self, api_client: "AsyncClient") -> None:
        api_client.cookies = {}
        resp = await api_client.get("/v1/battles/history")
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── GET /v1/battles/{battle_id} ──────────────────────────


class TestBattleDetails:
    async def test_happy_path(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, char, creature = await _setup_user_with_creature(session)
        wild_species = await _create_species(session)
        wild = await _create_wild_creature(session, wild_species)
        battle = await _create_battle_record(session, char, creature, wild.id)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get(f"/v1/battles/{battle.id}")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["id"] == str(battle.id)
        assert data["status"] == BattleStatus.FINISHED

    async def test_not_found(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, _creature = await _setup_user_with_creature(session)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get(f"/v1/battles/{uuid.uuid4()}")
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    async def test_wrong_user_cannot_see(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        _user1, char1, creature1 = await _setup_user_with_creature(session)
        user2, _char2, _creature2 = await _setup_user_with_creature(session)
        wild_species = await _create_species(session)
        wild = await _create_wild_creature(session, wild_species)
        battle = await _create_battle_record(session, char1, creature1, wild.id)
        api_client.cookies = _auth_cookies(user2.id)

        resp = await api_client.get(f"/v1/battles/{battle.id}")
        assert resp.status_code == status.HTTP_404_NOT_FOUND


# ── GET /v1/battles/{battle_id}/turns ────────────────────


class TestBattleTurns:
    async def test_happy_path(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, char, creature = await _setup_user_with_creature(session)
        wild_species = await _create_species(session)
        wild = await _create_wild_creature(session, wild_species)
        battle = await _create_battle_record(session, char, creature, wild.id)
        await _create_battle_turn(session, battle, 1)
        await _create_battle_turn(session, battle, 2)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get(f"/v1/battles/{battle.id}/turns")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert len(data) == 2

    async def test_not_found_for_non_participant(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        _user1, char1, creature1 = await _setup_user_with_creature(session)
        user2, _char2, _creature2 = await _setup_user_with_creature(session)
        wild_species = await _create_species(session)
        wild = await _create_wild_creature(session, wild_species)
        battle = await _create_battle_record(session, char1, creature1, wild.id)
        api_client.cookies = _auth_cookies(user2.id)

        resp = await api_client.get(f"/v1/battles/{battle.id}/turns")
        assert resp.status_code == status.HTTP_404_NOT_FOUND


# ── POST /v1/battles/start ───────────────────────────────


class TestStartBattle:
    async def test_start_wild_battle(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, creature = await _setup_user_with_creature(session)
        wild_species = await _create_species(session)
        wild = await _create_wild_creature(session, wild_species)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            "/v1/battles/start",
            json={
                "initiator_creature_id": str(creature.id),
                "opponent_creature_id": str(wild.id),
                "battle_type": BattleType.WILD,
            },
        )
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["battle_type"] == BattleType.WILD
        assert data["status"] == BattleStatus.ACTIVE

    async def test_start_pvp_battle(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user1, _char1, creature1 = await _setup_user_with_creature(session)
        _user2, char2, creature2 = await _setup_user_with_creature(session)
        api_client.cookies = _auth_cookies(user1.id)

        resp = await api_client.post(
            "/v1/battles/start",
            json={
                "initiator_creature_id": str(creature1.id),
                "opponent_creature_id": str(creature2.id),
                "battle_type": BattleType.PVP,
                "opponent_character_id": str(char2.id),
            },
        )
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["battle_type"] == BattleType.PVP

    async def test_already_in_battle(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, char, creature = await _setup_user_with_creature(session)
        wild_species = await _create_species(session)
        wild = await _create_wild_creature(session, wild_species)
        api_client.cookies = _auth_cookies(user.id)

        # Simulate an active battle by registering character in session manager
        from src.modules.battles.engine.state import BattleSession, CreatureBattleState

        fake_session = BattleSession(
            battle_id=uuid.uuid4(),
            battle_type=BattleType.WILD,
            initiator_id=char.id,
            opponent_id=None,
            initiator_state=CreatureBattleState(
                creature_id=creature.id,
                species_id=uuid.uuid4(),
                owner_character_id=char.id,
                level=5,
                current_hp=20,
                max_hp=20,
                base_stats={"attack": 12, "defense": 12, "special_attack": 14, "special_defense": 14, "speed": 12},
                types=["grass"],
            ),
        )
        battle_session_manager.create_session(fake_session)

        # Starting a battle while already in one should fail
        resp = await api_client.post(
            "/v1/battles/start",
            json={
                "initiator_creature_id": str(creature.id),
                "opponent_creature_id": str(wild.id),
                "battle_type": BattleType.WILD,
            },
        )
        assert resp.status_code == status.HTTP_409_CONFLICT

    async def test_creature_with_zero_hp(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        species = await _create_species(session)
        creature = await _create_creature(session, char, species, current_hp=0)
        await _create_party_slot(session, char, creature)
        wild_species = await _create_species(session)
        wild = await _create_wild_creature(session, wild_species)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            "/v1/battles/start",
            json={
                "initiator_creature_id": str(creature.id),
                "opponent_creature_id": str(wild.id),
                "battle_type": BattleType.WILD,
            },
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    async def test_unauthenticated(self, api_client: "AsyncClient") -> None:
        api_client.cookies = {}
        resp = await api_client.post(
            "/v1/battles/start",
            json={
                "initiator_creature_id": str(uuid.uuid4()),
                "opponent_creature_id": str(uuid.uuid4()),
                "battle_type": BattleType.WILD,
            },
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── POST /v1/battles/{battle_id}/action ──────────────────


class TestSubmitAction:
    async def test_submit_attack_wild_resolves_turn(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        """In wild battles, opponent action is auto-generated, so turn resolves immediately."""
        user, _char, creature = await _setup_user_with_creature(session)
        wild_species = await _create_species(session)
        wild = await _create_wild_creature(session, wild_species)
        api_client.cookies = _auth_cookies(user.id)

        # Start battle
        start_resp = await api_client.post(
            "/v1/battles/start",
            json={
                "initiator_creature_id": str(creature.id),
                "opponent_creature_id": str(wild.id),
                "battle_type": BattleType.WILD,
            },
        )
        assert start_resp.status_code == status.HTTP_200_OK
        battle_id = start_resp.json()["id"]

        # Submit action (no move_id = generic attack)
        action_resp = await api_client.post(
            f"/v1/battles/{battle_id}/action",
            json={"action": "attack"},
        )
        assert action_resp.status_code == status.HTTP_200_OK
        data = action_resp.json()
        assert data["status"] == "resolved"
        assert data["turn_result"] is not None

    async def test_no_active_battle(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, _creature = await _setup_user_with_creature(session)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            f"/v1/battles/{uuid.uuid4()}/action",
            json={"action": "attack"},
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND


# ── POST /v1/battles/{battle_id}/forfeit ─────────────────


class TestForfeitBattle:
    async def test_forfeit_wild_battle(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, creature = await _setup_user_with_creature(session)
        wild_species = await _create_species(session)
        wild = await _create_wild_creature(session, wild_species)
        api_client.cookies = _auth_cookies(user.id)

        start_resp = await api_client.post(
            "/v1/battles/start",
            json={
                "initiator_creature_id": str(creature.id),
                "opponent_creature_id": str(wild.id),
                "battle_type": BattleType.WILD,
            },
        )
        assert start_resp.status_code == status.HTTP_200_OK
        battle_id = start_resp.json()["id"]

        forfeit_resp = await api_client.post(f"/v1/battles/{battle_id}/forfeit")
        assert forfeit_resp.status_code == status.HTTP_200_OK
        data = forfeit_resp.json()
        assert data["status"] == BattleStatus.FORFEIT

    async def test_no_active_battle(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, _creature = await _setup_user_with_creature(session)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(f"/v1/battles/{uuid.uuid4()}/forfeit")
        assert resp.status_code == status.HTTP_404_NOT_FOUND


# ── POST /v1/battles/{battle_id}/run ─────────────────────


class TestAttemptRun:
    async def test_run_from_wild_battle(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, creature = await _setup_user_with_creature(session)
        wild_species = await _create_species(session)
        wild = await _create_wild_creature(session, wild_species)
        api_client.cookies = _auth_cookies(user.id)

        start_resp = await api_client.post(
            "/v1/battles/start",
            json={
                "initiator_creature_id": str(creature.id),
                "opponent_creature_id": str(wild.id),
                "battle_type": BattleType.WILD,
            },
        )
        assert start_resp.status_code == status.HTTP_200_OK
        battle_id = start_resp.json()["id"]

        run_resp = await api_client.post(f"/v1/battles/{battle_id}/run")
        assert run_resp.status_code == status.HTTP_200_OK
        data = run_resp.json()
        assert "success" in data
        assert "escape_chance" in data
        assert isinstance(data["escape_chance"], float)

    async def test_cannot_run_from_pvp(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user1, _char1, creature1 = await _setup_user_with_creature(session)
        _user2, char2, creature2 = await _setup_user_with_creature(session)
        api_client.cookies = _auth_cookies(user1.id)

        start_resp = await api_client.post(
            "/v1/battles/start",
            json={
                "initiator_creature_id": str(creature1.id),
                "opponent_creature_id": str(creature2.id),
                "battle_type": BattleType.PVP,
                "opponent_character_id": str(char2.id),
            },
        )
        assert start_resp.status_code == status.HTTP_200_OK
        battle_id = start_resp.json()["id"]

        run_resp = await api_client.post(f"/v1/battles/{battle_id}/run")
        assert run_resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    async def test_no_active_battle(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, _creature = await _setup_user_with_creature(session)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(f"/v1/battles/{uuid.uuid4()}/run")
        assert resp.status_code == status.HTTP_404_NOT_FOUND


# ── GET /v1/battles/{battle_id}/state ────────────────────


class TestBattleState:
    async def test_get_active_battle_state(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, creature = await _setup_user_with_creature(session)
        wild_species = await _create_species(session)
        wild = await _create_wild_creature(session, wild_species)
        api_client.cookies = _auth_cookies(user.id)

        start_resp = await api_client.post(
            "/v1/battles/start",
            json={
                "initiator_creature_id": str(creature.id),
                "opponent_creature_id": str(wild.id),
                "battle_type": BattleType.WILD,
            },
        )
        assert start_resp.status_code == status.HTTP_200_OK
        battle_id = start_resp.json()["id"]

        state_resp = await api_client.get(f"/v1/battles/{battle_id}/state")
        assert state_resp.status_code == status.HTTP_200_OK
        data = state_resp.json()
        assert data["battle_id"] == battle_id
        assert data["status"] == BattleStatus.ACTIVE
        assert data["your_creature"] is not None
        assert data["opponent_creature"] is not None

    async def test_no_active_session(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, _creature = await _setup_user_with_creature(session)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get(f"/v1/battles/{uuid.uuid4()}/state")
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    async def test_non_participant_cannot_see_state(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        _user1, char1, creature1 = await _setup_user_with_creature(session)
        user2, _char2, _creature2 = await _setup_user_with_creature(session)

        # Manually register a battle session for user1 (avoids multi-commit issue)
        from src.modules.battles.engine.state import BattleSession, CreatureBattleState

        battle_id = uuid.uuid4()
        fake_session = BattleSession(
            battle_id=battle_id,
            battle_type=BattleType.WILD,
            initiator_id=char1.id,
            opponent_id=None,
            initiator_state=CreatureBattleState(
                creature_id=creature1.id,
                species_id=uuid.uuid4(),
                owner_character_id=char1.id,
                level=5,
                current_hp=20,
                max_hp=20,
                base_stats={"attack": 12, "defense": 12, "special_attack": 14, "special_defense": 14, "speed": 12},
                types=["grass"],
            ),
        )
        battle_session_manager.create_session(fake_session)

        # user2 tries to see state -- should get 404 since they are not a participant
        api_client.cookies = _auth_cookies(user2.id)
        resp = await api_client.get(f"/v1/battles/{battle_id}/state")
        assert resp.status_code == status.HTTP_404_NOT_FOUND
