from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import select

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.modules.auth.models import User as UserModel
from src.modules.battle_challenges.constants import ApplicantStatus, ChallengeStatus
from src.modules.battle_challenges.dto import (
    ApplicantCreateDTO,
    ApplicantReadDTO,
    BattleChallengeCreateDTO,
    BattleChallengeDetailDTO,
    BattleChallengeListDTO,
    BattleChallengeReadDTO,
)
from src.modules.battle_challenges.repositories import (
    BattleChallengeApplicantRepository,
    BattleChallengeRepository,
)

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from src.core.types.repositories import PaginatedResult
    from src.modules.auth.models import User


async def create_challenge(
    session: AsyncSession,
    challenger_id: uuid.UUID,
    ttl_minutes: int,
) -> BattleChallengeReadDTO:
    repo = BattleChallengeRepository(session)

    existing = await repo.get_active_for_user(challenger_id)
    if existing is not None:
        msg = "User already has an open challenge"
        raise ConflictError(msg)

    now = datetime.now(tz=UTC)
    dto = BattleChallengeCreateDTO(
        challenger_id=challenger_id,
        expires_at=now + timedelta(minutes=ttl_minutes),
    )
    return await repo.save(dto)


async def find_or_create_challenge(
    session: AsyncSession,
    challenger_id: uuid.UUID,
    ttl_minutes: int,
) -> BattleChallengeReadDTO:
    """Find existing open challenge for user, or create a new one."""
    repo = BattleChallengeRepository(session)

    existing = await repo.get_active_for_user(challenger_id)
    if existing is not None:
        return BattleChallengeReadDTO.model_validate(existing)

    now = datetime.now(tz=UTC)
    dto = BattleChallengeCreateDTO(
        challenger_id=challenger_id,
        expires_at=now + timedelta(minutes=ttl_minutes),
    )
    return await repo.save(dto)


async def apply_to_challenge(
    session: AsyncSession,
    challenge_id: uuid.UUID,
    applicant_id: uuid.UUID,
) -> ApplicantReadDTO:
    repo = BattleChallengeRepository(session)
    challenge = await repo.get_by_id(challenge_id)

    if challenge is None:
        msg = "Challenge not found"
        raise NotFoundError(msg)

    now = datetime.now(tz=UTC)
    if challenge.status != ChallengeStatus.OPEN or challenge.expires_at <= now:
        msg = "Challenge is no longer available"
        raise NotFoundError(msg)

    if challenge.challenger_id == applicant_id:
        msg = "Cannot apply to your own challenge"
        raise ValidationError(msg)

    applicant_repo = BattleChallengeApplicantRepository(session)
    existing = await applicant_repo.get_by_challenge_and_applicant(challenge_id, applicant_id)
    if existing is not None:
        msg = "Already applied to this challenge"
        raise ConflictError(msg)

    dto = ApplicantCreateDTO(challenge_id=challenge_id, applicant_id=applicant_id)
    applicant = await applicant_repo.save(dto)

    return ApplicantReadDTO(
        id=applicant.id,
        challenge_id=applicant.challenge_id,
        applicant_id=applicant.applicant_id,
        status=applicant.status,
        created_at=applicant.created_at,
    )


async def accept_applicant(
    session: AsyncSession,
    challenge_id: uuid.UUID,
    applicant_entry_id: uuid.UUID,
    challenger_id: uuid.UUID,
) -> tuple[BattleChallengeReadDTO, list[uuid.UUID]]:
    repo = BattleChallengeRepository(session)
    challenge = await repo.get_for_update(challenge_id)

    if challenge is None:
        msg = "Challenge not found"
        raise NotFoundError(msg)

    if challenge.challenger_id != challenger_id:
        msg = "Only the challenger can accept applicants"
        raise ValidationError(msg)

    if challenge.status != ChallengeStatus.OPEN:
        msg = "Challenge is not open"
        raise ConflictError(msg)

    applicant_repo = BattleChallengeApplicantRepository(session)
    applicant = await applicant_repo.get_by_id(applicant_entry_id)

    if applicant is None or applicant.challenge_id != challenge_id:
        msg = "Applicant not found"
        raise NotFoundError(msg)

    # Set challenge to FIGHTING, applicant to ACCEPTED
    challenge.status = ChallengeStatus.FIGHTING
    applicant.status = ApplicantStatus.ACCEPTED
    await session.flush()
    await session.refresh(challenge)

    # Decline all other pending applicants
    declined_user_ids = await applicant_repo.decline_all_except(challenge_id, applicant_entry_id)

    challenge_dto = BattleChallengeReadDTO.model_validate(challenge)
    return challenge_dto, declined_user_ids


async def cancel_challenge(
    session: AsyncSession,
    challenge_id: uuid.UUID,
    challenger_id: uuid.UUID,
) -> BattleChallengeReadDTO:
    repo = BattleChallengeRepository(session)
    challenge = await repo.get_by_id(challenge_id)

    if challenge is None:
        msg = "Challenge not found"
        raise NotFoundError(msg)

    if challenge.challenger_id != challenger_id:
        msg = "Only the challenger can cancel"
        raise ValidationError(msg)

    if challenge.status != ChallengeStatus.OPEN:
        msg = "Challenge is not open"
        raise ConflictError(msg)

    challenge.status = ChallengeStatus.CANCELLED
    await session.flush()
    await session.refresh(challenge)

    return BattleChallengeReadDTO.model_validate(challenge)


async def get_challenge_detail(
    session: AsyncSession,
    challenge_id: uuid.UUID,
    user_id: uuid.UUID,
) -> BattleChallengeDetailDTO:
    repo = BattleChallengeRepository(session)
    challenge = await repo.get_with_applicants(challenge_id)

    if challenge is None:
        msg = "Challenge not found"
        raise NotFoundError(msg)

    if challenge.challenger_id != user_id:
        msg = "Only the challenger can view details"
        raise NotFoundError(msg)

    applicants = [
        ApplicantReadDTO(
            id=a.id,
            challenge_id=a.challenge_id,
            applicant_id=a.applicant_id,
            applicant_username=a.applicant.username if a.applicant else None,
            applicant_display_name=a.applicant.display_name if a.applicant else None,
            status=a.status,
            created_at=a.created_at,
        )
        for a in challenge.applicants
    ]

    return BattleChallengeDetailDTO(
        id=challenge.id,
        challenger_id=challenge.challenger_id,
        status=challenge.status,
        battle_id=challenge.battle_id,
        created_at=challenge.created_at,
        expires_at=challenge.expires_at,
        applicants=applicants,
    )


async def get_my_challenges(
    session: AsyncSession,
    user_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> PaginatedResult[BattleChallengeListDTO]:
    repo = BattleChallengeRepository(session)
    return await repo.get_paginated_for_user(user_id, limit=limit, offset=offset)


async def resolve_user_by_telegram_id(session: AsyncSession, telegram_id: int) -> User | None:

    query = select(UserModel).where(UserModel.telegram_id == telegram_id)
    result = await session.execute(query)
    return result.scalar_one_or_none()
