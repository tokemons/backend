"""Integration tests for breeding router endpoints."""

import uuid
from typing import TYPE_CHECKING

from fastapi import status

from src.modules.auth.models import User
from src.modules.breeding.models import Egg
from src.modules.characters.models import PlayerCharacter
from src.modules.creature_species.constants import CreatureType
from src.modules.creature_species.models import CreatureSpecies
from src.modules.currency.models import CurrencyAccount
from src.modules.player_creatures.models import CreatureBreedingInfo, PlayerCreature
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
    egg_groups: list[str] | None = None,
    gender_ratio: int | None = 4,
    hatch_steps: int = 100,
) -> CreatureSpecies:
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
        egg_groups=egg_groups or ["field"],
        gender_ratio=gender_ratio,
        hatch_steps=hatch_steps,
    )
    session.add(species)
    await session.flush()
    return species


async def _create_creature(
    session: "AsyncSession",
    character: PlayerCharacter,
    species: CreatureSpecies,
    *,
    gender: str = "male",
) -> PlayerCreature:
    creature = PlayerCreature(
        id=uuid.uuid4(),
        owner_character_id=character.id,
        species_id=species.id,
        level=10,
        experience=0,
        nature="hardy",
        gender=gender,
        iv_hp=15,
        iv_attack=15,
        iv_defense=15,
        iv_special_attack=15,
        iv_special_defense=15,
        iv_speed=15,
        current_hp=30,
        max_hp=30,
        attack=18,
        defense=18,
        special_attack=20,
        special_defense=20,
        speed=18,
    )
    session.add(creature)
    await session.flush()
    return creature


async def _create_breeding_info(
    session: "AsyncSession",
    creature: PlayerCreature,
    *,
    breed_count: int = 0,
    generation: int = 0,
) -> CreatureBreedingInfo:
    info = CreatureBreedingInfo(
        id=uuid.uuid4(),
        creature_id=creature.id,
        generation=generation,
        breed_count=breed_count,
    )
    session.add(info)
    await session.flush()
    return info


async def _create_currency_account(
    session: "AsyncSession",
    character: PlayerCharacter,
    *,
    currency_code: str = "TOKECOIN",
    balance: int = 100_000,
) -> CurrencyAccount:
    account = CurrencyAccount(
        id=uuid.uuid4(),
        owner_character_id=character.id,
        currency_code=currency_code,
        balance=balance,
    )
    session.add(account)
    await session.flush()
    return account


async def _create_egg(
    session: "AsyncSession",
    character: PlayerCharacter,
    species: CreatureSpecies,
    *,
    current_steps: int = 0,
    required_steps: int = 100,
) -> Egg:
    egg = Egg(
        id=uuid.uuid4(),
        owner_character_id=character.id,
        species_id=species.id,
        current_steps=current_steps,
        required_steps=required_steps,
        inherited_moves=[],
    )
    session.add(egg)
    await session.flush()
    return egg


async def _setup_breedable_pair(
    session: "AsyncSession",
) -> tuple[User, PlayerCharacter, PlayerCreature, PlayerCreature, CreatureSpecies]:
    """Create user, character, and a compatible male/female pair with breeding info and currency."""
    user = await _create_user(session)
    char = await _create_character(session, user)
    species = await _create_species(session, egg_groups=["field"], gender_ratio=4)
    male = await _create_creature(session, char, species, gender="male")
    female = await _create_creature(session, char, species, gender="female")
    await _create_breeding_info(session, male)
    await _create_breeding_info(session, female)
    await _create_currency_account(session, char, currency_code="TOKECOIN", balance=1_000_000)
    return user, char, male, female, species


# ── GET /v1/breeding/compatibility ───────────────────────


class TestCheckCompatibility:
    async def test_compatible_pair(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, male, female, _species = await _setup_breedable_pair(session)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get(
            "/v1/breeding/compatibility",
            params={"parent1_id": str(male.id), "parent2_id": str(female.id)},
        )
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["compatible"] is True

    async def test_same_creature_incompatible(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        species = await _create_species(session)
        creature = await _create_creature(session, char, species)
        await _create_breeding_info(session, creature)
        await _create_currency_account(session, char)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get(
            "/v1/breeding/compatibility",
            params={"parent1_id": str(creature.id), "parent2_id": str(creature.id)},
        )
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["compatible"] is False

    async def test_creature_not_found(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        await _create_character(session, user)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get(
            "/v1/breeding/compatibility",
            params={"parent1_id": str(uuid.uuid4()), "parent2_id": str(uuid.uuid4())},
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    async def test_unauthenticated(self, api_client: "AsyncClient") -> None:
        api_client.cookies = {}
        resp = await api_client.get(
            "/v1/breeding/compatibility",
            params={"parent1_id": str(uuid.uuid4()), "parent2_id": str(uuid.uuid4())},
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── POST /v1/breeding/breed ──────────────────────────────


class TestBreedOffChain:
    async def test_breed_happy_path(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, male, female, _species = await _setup_breedable_pair(session)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            "/v1/breeding/breed",
            json={"parent1_id": str(male.id), "parent2_id": str(female.id)},
        )
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert "id" in data
        assert data["current_steps"] == 0
        assert data["required_steps"] > 0

    async def test_breed_same_gender_fails(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        species = await _create_species(session, egg_groups=["field"])
        male1 = await _create_creature(session, char, species, gender="male")
        male2 = await _create_creature(session, char, species, gender="male")
        await _create_breeding_info(session, male1)
        await _create_breeding_info(session, male2)
        await _create_currency_account(session, char)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            "/v1/breeding/breed",
            json={"parent1_id": str(male1.id), "parent2_id": str(male2.id)},
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


# ── GET /v1/breeding/eggs ────────────────────────────────


class TestListEggs:
    async def test_empty_list(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        await _create_character(session, user)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get("/v1/breeding/eggs")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["items"] == []
        assert data["total"] == 0

    async def test_with_eggs(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        species = await _create_species(session)
        await _create_egg(session, char, species)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get("/v1/breeding/eggs")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["total"] == 1


# ── GET /v1/breeding/eggs/{egg_id} ───────────────────────


class TestGetEgg:
    async def test_happy_path(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        species = await _create_species(session)
        egg = await _create_egg(session, char, species)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get(f"/v1/breeding/eggs/{egg.id}")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["id"] == str(egg.id)

    async def test_not_found(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        await _create_character(session, user)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get(f"/v1/breeding/eggs/{uuid.uuid4()}")
        assert resp.status_code == status.HTTP_404_NOT_FOUND


# ── POST /v1/breeding/eggs/{egg_id}/steps ────────────────


class TestAddSteps:
    async def test_add_steps(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        species = await _create_species(session)
        egg = await _create_egg(session, char, species, required_steps=200)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            f"/v1/breeding/eggs/{egg.id}/steps",
            params={"steps": 50},
        )
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["current_steps"] == 50

    async def test_steps_capped_at_required(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        species = await _create_species(session)
        egg = await _create_egg(session, char, species, required_steps=50)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            f"/v1/breeding/eggs/{egg.id}/steps",
            params={"steps": 9999},
        )
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["current_steps"] == 50

    async def test_egg_not_found(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        await _create_character(session, user)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            f"/v1/breeding/eggs/{uuid.uuid4()}/steps",
            params={"steps": 10},
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND


# ── POST /v1/breeding/eggs/{egg_id}/hatch ────────────────


class TestHatchEgg:
    async def test_hatch_ready_egg(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        species = await _create_species(session, hatch_steps=100)
        egg = await _create_egg(session, char, species, current_steps=100, required_steps=100)
        # Save IDs before the API call commits (which expires SQLAlchemy objects)
        egg_id = egg.id
        species_id = species.id
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(f"/v1/breeding/eggs/{egg_id}/hatch")
        assert resp.status_code == status.HTTP_201_CREATED
        data = resp.json()
        assert data["egg"]["hatched_at"] is not None
        assert data["creature"] is not None
        assert data["creature"]["species_id"] == str(species_id)

    async def test_hatch_not_ready(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        char = await _create_character(session, user)
        species = await _create_species(session)
        egg = await _create_egg(session, char, species, current_steps=10, required_steps=100)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(f"/v1/breeding/eggs/{egg.id}/hatch")
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


# ── GET /v1/breeding/breed/fee-table ─────────────────────


class TestFeeTable:
    async def test_fee_table(self, api_client: "AsyncClient") -> None:
        # fee-table is a public endpoint but uses AuthAwareDishkaRoute
        # It does not require auth (no `user` parameter in the route)
        resp = await api_client.get("/v1/breeding/breed/fee-table")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert "rows" in data
        assert len(data["rows"]) > 0
        assert "fee_nanoton" in data["rows"][0]


# ── GET /v1/breeding/breed/requests ──────────────────────


# ── POST /v1/breeding/breed/on-chain ──────────────────────


class TestCreateOnChainRequest:
    async def test_happy_path(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, male, female, _species = await _setup_breedable_pair(session)
        user_id = user.id
        male_id = str(male.id)
        female_id = str(female.id)
        api_client.cookies = _auth_cookies(user_id)

        resp = await api_client.post(
            "/v1/breeding/breed/on-chain",
            json={"sire_creature_id": male_id, "dam_creature_id": female_id},
        )
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["status"] == "pending"
        assert data["sire_creature_id"] == male_id
        assert data["dam_creature_id"] == female_id
        assert data["fee_paid"] > 0

    async def test_creature_not_found(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        await _create_character(session, user)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            "/v1/breeding/breed/on-chain",
            json={"sire_creature_id": str(uuid.uuid4()), "dam_creature_id": str(uuid.uuid4())},
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    async def test_unauthenticated(self, api_client: "AsyncClient") -> None:
        api_client.cookies = {}
        resp = await api_client.post(
            "/v1/breeding/breed/on-chain",
            json={"sire_creature_id": str(uuid.uuid4()), "dam_creature_id": str(uuid.uuid4())},
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── POST /v1/breeding/breed/confirm ──────────────────────


class TestConfirmOnChainBreed:
    async def test_happy_path(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, male, female, _species = await _setup_breedable_pair(session)
        male_id = str(male.id)
        female_id = str(female.id)
        api_client.cookies = _auth_cookies(user.id)

        # First create a request
        resp = await api_client.post(
            "/v1/breeding/breed/on-chain",
            json={"sire_creature_id": male_id, "dam_creature_id": female_id},
        )
        assert resp.status_code == status.HTTP_200_OK
        request_id = resp.json()["id"]

        # Then confirm it
        resp = await api_client.post(
            "/v1/breeding/breed/confirm",
            json={"request_id": request_id, "tx_hash": "0xabc123def456"},
        )
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["status"] == "completed"
        assert data["tx_hash"] == "0xabc123def456"

    async def test_request_not_found(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        await _create_character(session, user)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            "/v1/breeding/breed/confirm",
            json={"request_id": str(uuid.uuid4()), "tx_hash": "0xabc"},
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    async def test_unauthenticated(self, api_client: "AsyncClient") -> None:
        api_client.cookies = {}
        resp = await api_client.post(
            "/v1/breeding/breed/confirm",
            json={"request_id": str(uuid.uuid4()), "tx_hash": "0xabc"},
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── POST /v1/breeding/breed/cancel ───────────────────────


class TestCancelOnChainBreed:
    async def test_happy_path(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user, _char, male, female, _species = await _setup_breedable_pair(session)
        male_id = str(male.id)
        female_id = str(female.id)
        api_client.cookies = _auth_cookies(user.id)

        # First create a request
        resp = await api_client.post(
            "/v1/breeding/breed/on-chain",
            json={"sire_creature_id": male_id, "dam_creature_id": female_id},
        )
        assert resp.status_code == status.HTTP_200_OK
        request_id = resp.json()["id"]

        # Then cancel it
        resp = await api_client.post(
            "/v1/breeding/breed/cancel",
            json={"request_id": request_id},
        )
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["status"] == "cancelled"
        assert data["completed_at"] is not None

    async def test_request_not_found(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        await _create_character(session, user)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.post(
            "/v1/breeding/breed/cancel",
            json={"request_id": str(uuid.uuid4())},
        )
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    async def test_unauthenticated(self, api_client: "AsyncClient") -> None:
        api_client.cookies = {}
        resp = await api_client.post(
            "/v1/breeding/breed/cancel",
            json={"request_id": str(uuid.uuid4())},
        )
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED


# ── GET /v1/breeding/breed/requests ──────────────────────


class TestListRequests:
    async def test_empty_list(self, api_client: "AsyncClient", session: "AsyncSession") -> None:
        user = await _create_user(session)
        await _create_character(session, user)
        api_client.cookies = _auth_cookies(user.id)

        resp = await api_client.get("/v1/breeding/breed/requests")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["items"] == []
        assert data["total"] == 0
