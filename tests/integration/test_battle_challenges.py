import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from fastapi import status

from src.modules.auth.models import User
from src.modules.battle_challenges.constants import ChallengeStatus
from src.modules.battle_challenges.models import BattleChallenge, BattleChallengeApplicant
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

        resp = await api_client.get("/v1/battle-challenges/my", cookies=cookies)
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["items"] == []
        assert data["total"] == 0

    async def test_with_challenges(self, api_client: AsyncClient, session: AsyncSession) -> None:
        user = await _create_user(session)
        await _create_challenge(session, user.id)
        cookies = _auth_cookies(user.id, [])

        resp = await api_client.get("/v1/battle-challenges/my", cookies=cookies)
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

        resp = await api_client.get(f"/v1/battle-challenges/{challenge.id}", cookies=cookies)
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["id"] == str(challenge.id)
        assert len(data["applicants"]) == 1

    async def test_not_found_wrong_user(self, api_client: AsyncClient, session: AsyncSession) -> None:
        owner = await _create_user(session)
        other = await _create_user(session)
        challenge = await _create_challenge(session, owner.id)
        cookies = _auth_cookies(other.id, [])

        resp = await api_client.get(f"/v1/battle-challenges/{challenge.id}", cookies=cookies)
        assert resp.status_code == status.HTTP_404_NOT_FOUND


class TestAcceptApplicant:
    async def test_happy_path(self, api_client: AsyncClient, session: AsyncSession) -> None:
        challenger = await _create_user(session)
        applicant_user = await _create_user(session)
        challenge = await _create_challenge(session, challenger.id)
        applicant = await _create_applicant(session, challenge.id, applicant_user.id)
        cookies = _auth_cookies(challenger.id, [])

        resp = await api_client.post(
            f"/v1/battle-challenges/{challenge.id}/accept/{applicant.id}",
            cookies=cookies,
        )
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["status"] == ChallengeStatus.FIGHTING

    async def test_non_challenger(self, api_client: AsyncClient, session: AsyncSession) -> None:
        challenger = await _create_user(session)
        other = await _create_user(session)
        challenge = await _create_challenge(session, challenger.id)
        applicant = await _create_applicant(session, challenge.id, other.id)
        cookies = _auth_cookies(other.id, [])

        resp = await api_client.post(
            f"/v1/battle-challenges/{challenge.id}/accept/{applicant.id}",
            cookies=cookies,
        )
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


class TestCancelChallenge:
    async def test_happy_path(self, api_client: AsyncClient, session: AsyncSession) -> None:
        user = await _create_user(session)
        challenge = await _create_challenge(session, user.id)
        cookies = _auth_cookies(user.id, [])

        resp = await api_client.post(f"/v1/battle-challenges/{challenge.id}/cancel", cookies=cookies)
        assert resp.status_code == status.HTTP_200_OK
        assert resp.json()["detail"] == "Challenge cancelled"

    async def test_non_challenger(self, api_client: AsyncClient, session: AsyncSession) -> None:
        owner = await _create_user(session)
        other = await _create_user(session)
        challenge = await _create_challenge(session, owner.id)
        cookies = _auth_cookies(other.id, [])

        resp = await api_client.post(f"/v1/battle-challenges/{challenge.id}/cancel", cookies=cookies)
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
