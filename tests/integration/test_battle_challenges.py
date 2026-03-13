import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from fastapi import status

from src.modules.auth.models import User
from src.modules.battle_challenges.constants import ChallengeStatus
from src.modules.battle_challenges.models import BattleChallenge, BattleChallengeApplicant
from src.modules.characters.models import PlayerCharacter
from src.modules.creature_species.constants import CreatureType
from src.modules.creature_species.models import CreatureSpecies
from src.modules.player_creatures.models import PartySlot, PlayerCreature
from tests.integration.conftest import create_jwt_service

if TYPE_CHECKING:
    from httpx import AsyncClient
    from sqlalchemy.ext.asyncio import AsyncSession


def _auth_cookies(user_id: uuid.UUID, permissions: list[str]) -> dict[str, str]:
    jwt_service = create_jwt_service()
    token = jwt_service.create_access_token(user_id, permissions)
    return {"access_token": token}


async def _create_user(session: AsyncSession, *, telegram_id: int | None = None) -> User:
    user = User(id=uuid.uuid4(), wallet_addresses=[], telegram_id=telegram_id)
    session.add(user)
    await session.flush()
    return user


async def _create_user_with_creature(
    session: "AsyncSession",
) -> tuple[User, PlayerCharacter, PlayerCreature]:
    """Create a user with public_key, character, species, creature and party slot 0."""
    public_key = uuid.uuid4().hex[:64]
    user = User(id=uuid.uuid4(), public_key=public_key, wallet_addresses=[])
    session.add(user)
    await session.flush()

    char = PlayerCharacter(
        id=uuid.uuid4(),
        user_id=public_key,
        display_name=f"hero-{uuid.uuid4().hex[:8]}",
    )
    session.add(char)
    await session.flush()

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

    creature = PlayerCreature(
        id=uuid.uuid4(),
        owner_character_id=char.id,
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

    slot = PartySlot(id=uuid.uuid4(), character_id=char.id, creature_id=creature.id, slot=0)
    session.add(slot)
    await session.flush()

    return user, char, creature


async def _create_challenge(
    session: AsyncSession,
    challenger_id: uuid.UUID,
    *,
    challenge_status: ChallengeStatus = ChallengeStatus.OPEN,
    expires_at: datetime | None = None,
) -> BattleChallenge:
    now = datetime.now(tz=UTC)
    challenge = BattleChallenge(
        id=uuid.uuid4(),
        challenger_id=challenger_id,
        status=challenge_status,
        expires_at=expires_at or (now + timedelta(minutes=10)),
    )
    session.add(challenge)
    await session.flush()
    return challenge


async def _create_applicant(
    session: AsyncSession,
    challenge_id: uuid.UUID,
    applicant_id: uuid.UUID,
) -> BattleChallengeApplicant:
    applicant = BattleChallengeApplicant(
        id=uuid.uuid4(),
        challenge_id=challenge_id,
        applicant_id=applicant_id,
    )
    session.add(applicant)
    await session.flush()
    return applicant


class TestGetMyChallenge:
    async def test_empty_list(self, api_client: AsyncClient, session: AsyncSession) -> None:
        user = await _create_user(session)
        cookies = _auth_cookies(user.id, [])

        api_client.cookies.update(cookies)
        resp = await api_client.get("/v1/battle-challenges/my")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["items"] == []
        assert data["total"] == 0

    async def test_with_challenges(self, api_client: AsyncClient, session: AsyncSession) -> None:
        user = await _create_user(session)
        await _create_challenge(session, user.id)
        cookies = _auth_cookies(user.id, [])

        api_client.cookies.update(cookies)
        resp = await api_client.get("/v1/battle-challenges/my")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["total"] == 1
        assert len(data["items"]) == 1


class TestGetChallengeDetail:
    async def test_happy_path(self, api_client: AsyncClient, session: AsyncSession) -> None:
        user = await _create_user(session)
        challenge = await _create_challenge(session, user.id)
        applicant_user = await _create_user(session)
        await _create_applicant(session, challenge.id, applicant_user.id)
        cookies = _auth_cookies(user.id, [])

        api_client.cookies.update(cookies)
        resp = await api_client.get(f"/v1/battle-challenges/{challenge.id}")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["id"] == str(challenge.id)
        assert len(data["applicants"]) == 1

    async def test_not_found_wrong_user(self, api_client: AsyncClient, session: AsyncSession) -> None:
        owner = await _create_user(session)
        other = await _create_user(session)
        challenge = await _create_challenge(session, owner.id)
        cookies = _auth_cookies(other.id, [])

        api_client.cookies.update(cookies)
        resp = await api_client.get(f"/v1/battle-challenges/{challenge.id}")
        assert resp.status_code == status.HTTP_404_NOT_FOUND


class TestAcceptApplicant:
    async def test_happy_path(self, api_client: AsyncClient, session: AsyncSession) -> None:
        challenger, _, _ = await _create_user_with_creature(session)
        applicant_user, _, _ = await _create_user_with_creature(session)
        challenge = await _create_challenge(session, challenger.id)
        applicant = await _create_applicant(session, challenge.id, applicant_user.id)
        cookies = _auth_cookies(challenger.id, [])

        api_client.cookies.update(cookies)
        resp = await api_client.post(
            f"/v1/battle-challenges/{challenge.id}/accept/{applicant.id}",
        )
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["status"] == ChallengeStatus.FIGHTING
        assert data["battle_id"] is not None

    async def test_non_challenger(self, api_client: AsyncClient, session: AsyncSession) -> None:
        challenger = await _create_user(session)
        other = await _create_user(session)
        challenge = await _create_challenge(session, challenger.id)
        applicant = await _create_applicant(session, challenge.id, other.id)
        cookies = _auth_cookies(other.id, [])

        api_client.cookies.update(cookies)
        resp = await api_client.post(
            f"/v1/battle-challenges/{challenge.id}/accept/{applicant.id}",
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


class TestCancelChallenge:
    async def test_happy_path(self, api_client: AsyncClient, session: AsyncSession) -> None:
        user = await _create_user(session)
        challenge = await _create_challenge(session, user.id)
        cookies = _auth_cookies(user.id, [])

        api_client.cookies.update(cookies)
        resp = await api_client.post(f"/v1/battle-challenges/{challenge.id}/cancel")
        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["detail"] == "Challenge cancelled"

    async def test_non_challenger(self, api_client: AsyncClient, session: AsyncSession) -> None:
        owner = await _create_user(session)
        other = await _create_user(session)
        challenge = await _create_challenge(session, owner.id)
        cookies = _auth_cookies(other.id, [])

        api_client.cookies.update(cookies)
        resp = await api_client.post(f"/v1/battle-challenges/{challenge.id}/cancel")
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
