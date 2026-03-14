from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

from src.core.events.events import BattleCompleted
from src.modules.battle_challenges.constants import ChallengeStatus
from src.modules.battle_challenges.handlers import handle_battle_completed


class TestHandleBattleCompleted:
    async def test_marks_fighting_challenge_as_completed(self) -> None:
        battle_id = uuid.uuid4()
        challenge = MagicMock()
        challenge.status = ChallengeStatus.FIGHTING

        repo_mock = MagicMock()
        repo_mock.get_by_battle_id = AsyncMock(return_value=challenge)

        session = AsyncMock()
        event = BattleCompleted(
            battle_id=battle_id,
            winner_character_id=uuid.uuid4(),
            loser_character_id=uuid.uuid4(),
            battle_type="pvp",
        )

        from unittest.mock import patch

        import src.modules.battle_challenges.handlers as handlers_mod

        with patch.object(handlers_mod, "BattleChallengeRepository", return_value=repo_mock):
            await handle_battle_completed(event, session)

        assert challenge.status == ChallengeStatus.COMPLETED

    async def test_ignores_non_fighting_challenge(self) -> None:
        battle_id = uuid.uuid4()
        challenge = MagicMock()
        challenge.status = ChallengeStatus.OPEN

        repo_mock = MagicMock()
        repo_mock.get_by_battle_id = AsyncMock(return_value=challenge)

        session = AsyncMock()
        event = BattleCompleted(
            battle_id=battle_id,
            winner_character_id=uuid.uuid4(),
            loser_character_id=uuid.uuid4(),
            battle_type="pvp",
        )

        from unittest.mock import patch

        import src.modules.battle_challenges.handlers as handlers_mod

        with patch.object(handlers_mod, "BattleChallengeRepository", return_value=repo_mock):
            await handle_battle_completed(event, session)

        assert challenge.status == ChallengeStatus.OPEN

    async def test_ignores_when_no_challenge_found(self) -> None:
        repo_mock = MagicMock()
        repo_mock.get_by_battle_id = AsyncMock(return_value=None)

        session = AsyncMock()
        event = BattleCompleted(
            battle_id=uuid.uuid4(),
            winner_character_id=uuid.uuid4(),
            loser_character_id=uuid.uuid4(),
            battle_type="pvp",
        )

        from unittest.mock import patch

        import src.modules.battle_challenges.handlers as handlers_mod

        with patch.object(handlers_mod, "BattleChallengeRepository", return_value=repo_mock):
            await handle_battle_completed(event, session)

        # Should not raise
