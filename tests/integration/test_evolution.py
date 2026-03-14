"""Integration tests for evolution router endpoints."""

import uuid
from typing import TYPE_CHECKING

from fastapi import status

from src.modules.auth.models import User
from src.modules.characters.models import PlayerCharacter
from src.modules.creature_species.constants import CreatureType
from src.modules.creature_species.models import CreatureSpecies
from src.modules.evolution.constants import EvolutionTriggerType
from src.modules.evolution.models import EvolutionTrigger
from src.modules.player_creatures.models import PlayerCreature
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


async def _create_character(session: "AsyncSession", user: User) -> PlayerCharacter:
    char = PlayerCharacter(
        id=uuid.uuid4(),
        user_id=user.id,
        display_name=f"hero-{uuid.uuid4().hex[:8]}",
    )
    session.add(char)
    await session.flush()
    return char


async def _create_species(
    session: "AsyncSession",
    *,
    name: str = "TestSpecies",
) -> CreatureSpecies:
    species = CreatureSpecies(
        id=uuid.uuid4(),
        slug=f"species-{uuid.uuid4().hex[:8]}",
        name=name,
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


async def _create_creature(
    session: "AsyncSession",
    character: PlayerCharacter,
    species: CreatureSpecies,
    *,
    level: int = 5,
    happiness: int = 70,
) -> PlayerCreature:
    creature = PlayerCreature(
        id=uuid.uuid4(),
        owner_character_id=character.id,
        species_id=species.id,
        level=level,
        experience=0,
        nature="hardy",
        happiness=happiness,
        iv_hp=15,
        iv_attack=15,
        iv_defense=15,
        iv_special_attack=15,
        iv_special_defense=15,
        iv_speed=15,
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
    return creature


async def _create_evolution_trigger(
    session: "AsyncSession",
    from_species: CreatureSpecies,
    to_species: CreatureSpecies,
    *,
    trigger_type: EvolutionTriggerType = EvolutionTriggerType.LEVEL,
    trigger_value: int | None = 16,
    trigger_item_slug: str | None = None,
) -> EvolutionTrigger:
    trigger = EvolutionTrigger(
        id=uuid.uuid4(),
        from_species_id=from_species.id,
        to_species_id=to_species.id,
        trigger_type=trigger_type,
        trigger_value=trigger_value,
        trigger_item_slug=trigger_item_slug,
    )
    session.add(trigger)
    await session.flush()
    return trigger


# ── GET /v1/player-creatures/{creature_id}/evolution-options ──


class TestGetEvolutionOptions:
    async def test_with_eligible_option(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        base_species = await _create_species(session, name="Bulbasaur")
        evolved_species = await _create_species(session, name="Ivysaur")
        creature = await _create_creature(session, char, base_species, level=20)
        await _create_evolution_trigger(
            session,
            base_species,
            evolved_species,
            trigger_type=EvolutionTriggerType.LEVEL,
            trigger_value=16,
        )
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get(f"/v1/player-creatures/{creature.id}/evolution-options")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert len(data) == 1
        assert data[0]["to_species_id"] == str(evolved_species.id)
        assert data[0]["to_species_name"] == "Ivysaur"
        assert data[0]["is_eligible"] is True

    async def test_not_eligible_low_level(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        base_species = await _create_species(session, name="Charmander")
        evolved_species = await _create_species(session, name="Charmeleon")
        creature = await _create_creature(session, char, base_species, level=5)
        await _create_evolution_trigger(
            session,
            base_species,
            evolved_species,
            trigger_type=EvolutionTriggerType.LEVEL,
            trigger_value=16,
        )
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get(f"/v1/player-creatures/{creature.id}/evolution-options")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert len(data) == 1
        assert data[0]["is_eligible"] is False

    async def test_no_evolution_paths(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        species = await _create_species(session)
        creature = await _create_creature(session, char, species)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get(f"/v1/player-creatures/{creature.id}/evolution-options")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data == []

    async def test_creature_not_found(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        await _create_character(session, user)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get(f"/v1/player-creatures/{uuid.uuid4()}/evolution-options")
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    async def test_unauthenticated(self, api_client: "AsyncClient") -> None:
        api_client.cookies = {}
        resp = await api_client.get(f"/v1/player-creatures/{uuid.uuid4()}/evolution-options")
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── POST /v1/player-creatures/{creature_id}/evolve ───────


class TestEvolveCreature:
    async def test_evolve_by_level(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        base_species = await _create_species(session, name="Squirtle")
        evolved_species = await _create_species(session, name="Wartortle")
        evolved_species_id = evolved_species.id
        creature = await _create_creature(session, char, base_species, level=20)
        creature_id = creature.id
        await _create_evolution_trigger(
            session,
            base_species,
            evolved_species,
            trigger_type=EvolutionTriggerType.LEVEL,
            trigger_value=16,
        )
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            f"/v1/player-creatures/{creature_id}/evolve",
            json={"to_species_id": str(evolved_species_id)},
        )
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["from_species_name"] == "Squirtle"
        assert data["to_species_name"] == "Wartortle"
        assert data["creature"]["species_id"] == str(evolved_species_id)

    async def test_evolve_not_eligible(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        base_species = await _create_species(session, name="Pidgey")
        evolved_species = await _create_species(session, name="Pidgeotto")
        creature = await _create_creature(session, char, base_species, level=5)
        await _create_evolution_trigger(
            session,
            base_species,
            evolved_species,
            trigger_type=EvolutionTriggerType.LEVEL,
            trigger_value=18,
        )
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            f"/v1/player-creatures/{creature.id}/evolve",
            json={"to_species_id": str(evolved_species.id)},
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    async def test_evolve_no_path(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        species = await _create_species(session)
        creature = await _create_creature(session, char, species)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            f"/v1/player-creatures/{creature.id}/evolve",
            json={"to_species_id": str(uuid.uuid4())},
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    async def test_evolve_creature_not_found(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        await _create_character(session, user)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            f"/v1/player-creatures/{uuid.uuid4()}/evolve",
            json={"to_species_id": str(uuid.uuid4())},
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    async def test_unauthenticated(self, api_client: "AsyncClient") -> None:
        api_client.cookies = {}
        resp = await api_client.post(
            f"/v1/player-creatures/{uuid.uuid4()}/evolve",
            json={"to_species_id": str(uuid.uuid4())},
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    async def test_other_users_creature(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user1 = await _create_user(session)
        char1 = await _create_character(session, user1)
        user2 = await _create_user(session)
        await _create_character(session, user2)
        species = await _create_species(session)
        evolved_species = await _create_species(session, name="Evolved")
        creature = await _create_creature(session, char1, species, level=20)
        await _create_evolution_trigger(session, species, evolved_species, trigger_value=16)
        api_client.cookies = _auth_cookies(user2.id)

        resp = await api_client.post(
            f"/v1/player-creatures/{creature.id}/evolve",
            json={"to_species_id": str(evolved_species.id)},
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND
