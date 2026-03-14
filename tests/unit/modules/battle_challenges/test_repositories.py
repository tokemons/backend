import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.modules.battle_challenges.dto import ApplicantCreateDTO
from src.modules.battle_challenges.repositories import (
    BattleChallengeApplicantRepository,
    BattleChallengeRepository,
)
from tests.mimic.repo_helpers import make_count_result, make_scalar_result, make_scalars_result


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock()


# ---------------------------------------------------------------------------
# BattleChallengeRepository
# ---------------------------------------------------------------------------


class TestBattleChallengeRepository:
    async def test_get_with_applicants(self, mock_session: AsyncMock) -> None:
        challenge = MagicMock(id=uuid.uuid4())
        mock_session.execute.return_value = make_scalar_result(challenge)

        repo = BattleChallengeRepository(mock_session)
        result = await repo.get_with_applicants(challenge.id)

        assert result is challenge
        mock_session.execute.assert_awaited_once()

    async def test_get_with_applicants_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = BattleChallengeRepository(mock_session)
        result = await repo.get_with_applicants(uuid.uuid4())

        assert result is None

    async def test_get_active_for_user(self, mock_session: AsyncMock) -> None:
        challenge = MagicMock()
        mock_session.execute.return_value = make_scalar_result(challenge)

        repo = BattleChallengeRepository(mock_session)
        result = await repo.get_active_for_user(uuid.uuid4())

        assert result is challenge
        mock_session.execute.assert_awaited_once()

    async def test_get_active_for_user_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = BattleChallengeRepository(mock_session)
        result = await repo.get_active_for_user(uuid.uuid4())

        assert result is None

    async def test_get_for_update(self, mock_session: AsyncMock) -> None:
        challenge = MagicMock(id=uuid.uuid4())
        mock_session.execute.return_value = make_scalar_result(challenge)

        repo = BattleChallengeRepository(mock_session)
        result = await repo.get_for_update(challenge.id)

        assert result is challenge
        mock_session.execute.assert_awaited_once()

    async def test_get_for_update_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = BattleChallengeRepository(mock_session)
        result = await repo.get_for_update(uuid.uuid4())

        assert result is None

    async def test_expire_stale(self, mock_session: AsyncMock) -> None:
        row_with_id = (MagicMock(),)
        row_without_id = (None,)
        result_mock = MagicMock()
        result_mock.all.return_value = [row_with_id, row_without_id]
        mock_session.execute.return_value = result_mock

        repo = BattleChallengeRepository(mock_session)
        count, inline_ids = await repo.expire_stale(datetime.now(UTC))

        assert count == 2
        assert len(inline_ids) == 1
        mock_session.execute.assert_awaited_once()

    async def test_expire_stale_none(self, mock_session: AsyncMock) -> None:
        result_mock = MagicMock()
        result_mock.all.return_value = []
        mock_session.execute.return_value = result_mock

        repo = BattleChallengeRepository(mock_session)
        count, inline_ids = await repo.expire_stale(datetime.now(UTC))

        assert count == 0
        assert inline_ids == []

    async def test_get_paginated_for_user(self, mock_session: AsyncMock) -> None:
        now = datetime.now(UTC)
        row = MagicMock(
            id=uuid.uuid4(),
            status="open",
            created_at=now,
            expires_at=now,
            applicant_count=2,
        )
        result_mock = MagicMock()
        result_mock.all.return_value = [row]
        mock_session.execute.side_effect = [
            make_count_result(1),
            result_mock,
        ]

        repo = BattleChallengeRepository(mock_session)
        result = await repo.get_paginated_for_user(uuid.uuid4())

        assert result.total == 1
        assert len(result.items) == 1
        assert mock_session.execute.await_count == 2

    async def test_get_paginated_for_user_empty(self, mock_session: AsyncMock) -> None:
        result_mock = MagicMock()
        result_mock.all.return_value = []
        mock_session.execute.side_effect = [
            make_count_result(0),
            result_mock,
        ]

        repo = BattleChallengeRepository(mock_session)
        result = await repo.get_paginated_for_user(uuid.uuid4())

        assert result.total == 0
        assert result.items == []


class TestBattleChallengeApplicantRepository:
    async def test_save(self, mock_session: AsyncMock) -> None:
        data = ApplicantCreateDTO(challenge_id=uuid.uuid4(), applicant_id=uuid.uuid4())

        repo = BattleChallengeApplicantRepository(mock_session)
        result = await repo.save(data)

        mock_session.add.assert_called_once()
        mock_session.flush.assert_awaited_once()
        mock_session.refresh.assert_awaited_once()
        assert result is not None

    async def test_get_by_id(self, mock_session: AsyncMock) -> None:
        applicant = MagicMock(id=uuid.uuid4())
        mock_session.execute.return_value = make_scalar_result(applicant)

        repo = BattleChallengeApplicantRepository(mock_session)
        result = await repo.get_by_id(applicant.id)

        assert result is applicant
        mock_session.execute.assert_awaited_once()

    async def test_get_by_id_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = BattleChallengeApplicantRepository(mock_session)
        result = await repo.get_by_id(uuid.uuid4())

        assert result is None

    async def test_get_by_challenge_and_applicant(self, mock_session: AsyncMock) -> None:
        applicant = MagicMock()
        mock_session.execute.return_value = make_scalar_result(applicant)

        repo = BattleChallengeApplicantRepository(mock_session)
        result = await repo.get_by_challenge_and_applicant(uuid.uuid4(), uuid.uuid4())

        assert result is applicant
        mock_session.execute.assert_awaited_once()

    async def test_get_by_challenge_and_applicant_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = BattleChallengeApplicantRepository(mock_session)
        result = await repo.get_by_challenge_and_applicant(uuid.uuid4(), uuid.uuid4())

        assert result is None

    async def test_get_by_challenge(self, mock_session: AsyncMock) -> None:
        a1 = MagicMock()
        a2 = MagicMock()
        mock_session.execute.return_value = make_scalars_result([a1, a2])

        repo = BattleChallengeApplicantRepository(mock_session)
        result = await repo.get_by_challenge(uuid.uuid4())

        assert len(result) == 2
        mock_session.execute.assert_awaited_once()

    async def test_decline_all_except(self, mock_session: AsyncMock) -> None:
        declined_id = uuid.uuid4()
        mock_session.execute.side_effect = [
            make_scalars_result([declined_id]),
            MagicMock(),  # update statement result
        ]

        repo = BattleChallengeApplicantRepository(mock_session)
        result = await repo.decline_all_except(uuid.uuid4(), uuid.uuid4())

        assert result == [declined_id]
        assert mock_session.execute.await_count == 2

    async def test_decline_all_except_none_declined(self, mock_session: AsyncMock) -> None:
        mock_session.execute.side_effect = [
            make_scalars_result([]),
            MagicMock(),
        ]

        repo = BattleChallengeApplicantRepository(mock_session)
        result = await repo.decline_all_except(uuid.uuid4(), uuid.uuid4())

        assert result == []

    async def test_count_pending_applicants(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_count_result(3)

        repo = BattleChallengeApplicantRepository(mock_session)
        result = await repo.count_pending_applicants(uuid.uuid4())

        assert result == 3
        mock_session.execute.assert_awaited_once()

    async def test_count_pending_applicants_zero(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_count_result(0)

        repo = BattleChallengeApplicantRepository(mock_session)
        result = await repo.count_pending_applicants(uuid.uuid4())

        assert result == 0


class TestBattleChallengeRepositoryGetByBattleId:
    async def test_get_by_battle_id_returns_challenge(self, mock_session: AsyncMock) -> None:
        challenge = MagicMock(id=uuid.uuid4())
        mock_session.execute.return_value = make_scalar_result(challenge)

        repo = BattleChallengeRepository(mock_session)
        result = await repo.get_by_battle_id(uuid.uuid4())

        assert result is challenge
        mock_session.execute.assert_awaited_once()

    async def test_get_by_battle_id_not_found(self, mock_session: AsyncMock) -> None:
        mock_session.execute.return_value = make_scalar_result(None)

        repo = BattleChallengeRepository(mock_session)
        result = await repo.get_by_battle_id(uuid.uuid4())

        assert result is None
