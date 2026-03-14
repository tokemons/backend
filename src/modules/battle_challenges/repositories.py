from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import func, select, update
from sqlalchemy.orm import selectinload

from src.core.types.repositories import BaseRepository, PaginatedResult
from src.modules.battle_challenges.constants import ApplicantStatus, ChallengeStatus
from src.modules.battle_challenges.dto import (
    ApplicantCreateDTO,
    BattleChallengeCreateDTO,
    BattleChallengeListDTO,
    BattleChallengeReadDTO,
)
from src.modules.battle_challenges.models import BattleChallenge, BattleChallengeApplicant

if TYPE_CHECKING:
    import uuid
    from collections.abc import Sequence
    from datetime import datetime

    from sqlalchemy.ext.asyncio import AsyncSession


class BattleChallengeRepository(BaseRepository[BattleChallenge, BattleChallengeCreateDTO, BattleChallengeReadDTO]):
    _model = BattleChallenge
    _create_dto = BattleChallengeCreateDTO
    _read_dto = BattleChallengeReadDTO
    _default_order_by = (BattleChallenge.created_at.desc(),)

    async def get_with_applicants(self, challenge_id: uuid.UUID) -> BattleChallenge | None:
        query = (
            select(BattleChallenge)
            .where(BattleChallenge.id == challenge_id)
            .options(selectinload(BattleChallenge.applicants).selectinload(BattleChallengeApplicant.applicant))
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_active_for_user(self, user_id: uuid.UUID) -> BattleChallenge | None:
        query = select(BattleChallenge).where(
            BattleChallenge.challenger_id == user_id,
            BattleChallenge.status == ChallengeStatus.OPEN,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_battle_id(self, battle_id: uuid.UUID) -> BattleChallenge | None:
        query = select(BattleChallenge).where(BattleChallenge.battle_id == battle_id)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_for_update(self, challenge_id: uuid.UUID) -> BattleChallenge | None:
        query = select(BattleChallenge).where(BattleChallenge.id == challenge_id).with_for_update()
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def expire_stale(self, now: datetime) -> tuple[int, list[str]]:
        """Expire stale challenges. Return (count, inline_message_ids)."""
        stmt = (
            update(BattleChallenge)
            .where(
                BattleChallenge.status == ChallengeStatus.OPEN,
                BattleChallenge.expires_at <= now,
            )
            .values(status=ChallengeStatus.EXPIRED)
            .returning(BattleChallenge.inline_message_id)
        )
        result = await self._session.execute(stmt)
        rows = result.all()
        inline_ids = [row[0] for row in rows if row[0] is not None]
        return len(rows), inline_ids

    async def get_paginated_for_user(
        self,
        user_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> PaginatedResult[BattleChallengeListDTO]:
        base_filter = BattleChallenge.challenger_id == user_id

        count_query = select(func.count()).select_from(BattleChallenge).where(base_filter)
        total_result = await self._session.execute(count_query)
        total = total_result.scalar_one()

        query = (
            select(
                BattleChallenge.id,
                BattleChallenge.status,
                BattleChallenge.created_at,
                BattleChallenge.expires_at,
                func.count(BattleChallengeApplicant.id).label("applicant_count"),
            )
            .outerjoin(BattleChallengeApplicant)
            .where(base_filter)
            .group_by(BattleChallenge.id)
            .order_by(BattleChallenge.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self._session.execute(query)
        items = [BattleChallengeListDTO.model_validate(row, from_attributes=True) for row in result.all()]

        return PaginatedResult(items=items, total=total)


class BattleChallengeApplicantRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, data: ApplicantCreateDTO) -> BattleChallengeApplicant:
        applicant = BattleChallengeApplicant(**data.model_dump())
        self._session.add(applicant)
        await self._session.flush()
        await self._session.refresh(applicant)
        return applicant

    async def get_by_id(self, applicant_entry_id: uuid.UUID) -> BattleChallengeApplicant | None:
        query = select(BattleChallengeApplicant).where(BattleChallengeApplicant.id == applicant_entry_id)
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_challenge_and_applicant(
        self,
        challenge_id: uuid.UUID,
        applicant_id: uuid.UUID,
    ) -> BattleChallengeApplicant | None:
        query = select(BattleChallengeApplicant).where(
            BattleChallengeApplicant.challenge_id == challenge_id,
            BattleChallengeApplicant.applicant_id == applicant_id,
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_challenge(self, challenge_id: uuid.UUID) -> Sequence[BattleChallengeApplicant]:
        query = (
            select(BattleChallengeApplicant)
            .where(BattleChallengeApplicant.challenge_id == challenge_id)
            .order_by(BattleChallengeApplicant.created_at)
        )
        result = await self._session.execute(query)
        return result.scalars().all()

    async def count_pending_applicants(self, challenge_id: uuid.UUID) -> int:
        query = (
            select(func.count())
            .select_from(BattleChallengeApplicant)
            .where(
                BattleChallengeApplicant.challenge_id == challenge_id,
                BattleChallengeApplicant.status == ApplicantStatus.PENDING,
            )
        )
        result = await self._session.execute(query)
        return result.scalar_one()

    async def decline_all_except(self, challenge_id: uuid.UUID, accepted_id: uuid.UUID) -> list[uuid.UUID]:
        """Decline all applicants except the accepted one. Return declined applicant user IDs."""

        # Get the applicant_ids that will be declined
        query = select(BattleChallengeApplicant.applicant_id).where(
            BattleChallengeApplicant.challenge_id == challenge_id,
            BattleChallengeApplicant.id != accepted_id,
            BattleChallengeApplicant.status == ApplicantStatus.PENDING,
        )
        result = await self._session.execute(query)
        declined_user_ids = list(result.scalars().all())

        stmt = (
            update(BattleChallengeApplicant)
            .where(
                BattleChallengeApplicant.challenge_id == challenge_id,
                BattleChallengeApplicant.id != accepted_id,
                BattleChallengeApplicant.status == ApplicantStatus.PENDING,
            )
            .values(status=ApplicantStatus.DECLINED)
        )
        await self._session.execute(stmt)

        return declined_user_ids
