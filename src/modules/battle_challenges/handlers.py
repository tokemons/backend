from __future__ import annotations

from typing import TYPE_CHECKING

from src.modules.battle_challenges.constants import ChallengeStatus
from src.modules.battle_challenges.repositories import BattleChallengeRepository

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from src.core.events.events import BattleCompleted


async def handle_battle_completed(event: BattleCompleted, session: AsyncSession) -> None:
    """Update linked challenge to COMPLETED when battle ends."""
    repo = BattleChallengeRepository(session)
    challenge = await repo.get_by_battle_id(event.battle_id)
    if challenge is None or challenge.status != ChallengeStatus.FIGHTING:
        return
    challenge.status = ChallengeStatus.COMPLETED
