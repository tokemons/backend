from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.core.exceptions import ConflictError, NotFoundError, ValidationError
from src.modules.battle_challenges.constants import ApplicantStatus, ChallengeStatus
from src.modules.battle_challenges.services import (
    accept_applicant,
    apply_to_challenge,
    cancel_challenge,
    create_challenge,
    get_challenge_detail,
)
from tests.factories.battle_challenges import build_challenge_read_dto

_PATCH_CHALLENGE_REPO = "src.modules.battle_challenges.services.BattleChallengeRepository"
_PATCH_APPLICANT_REPO = "src.modules.battle_challenges.services.BattleChallengeApplicantRepository"


def _make_challenge_model(**kwargs: Any) -> MagicMock:
    now = datetime.now(tz=UTC)
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        "challenger_id": uuid.uuid4(),
        "status": ChallengeStatus.OPEN,
        "inline_message_id": None,
        "battle_id": None,
        "created_at": now,
        "expires_at": now + timedelta(minutes=10),
        "updated_at": now,
        "applicants": [],
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


def _make_applicant_model(**kwargs: Any) -> MagicMock:
    now = datetime.now(tz=UTC)
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        "challenge_id": uuid.uuid4(),
        "applicant_id": uuid.uuid4(),
        "status": ApplicantStatus.PENDING,
        "created_at": now,
    }
    defaults.update(kwargs)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


# ── Create Challenge ──


class TestCreateChallenge:
    async def test_happy_path(self) -> None:
        session = AsyncMock()
        challenger_id = uuid.uuid4()
        expected = build_challenge_read_dto(challenger_id=challenger_id)

        repo = AsyncMock()
        repo.get_active_for_user.return_value = None
        repo.save.return_value = expected

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo):
            result = await create_challenge(session, challenger_id, ttl_minutes=10)

        assert result == expected
        repo.get_active_for_user.assert_awaited_once_with(challenger_id)
        repo.save.assert_awaited_once()

    async def test_conflict_existing_open_challenge(self) -> None:
        session = AsyncMock()
        challenger_id = uuid.uuid4()
        existing = _make_challenge_model(challenger_id=challenger_id)

        repo = AsyncMock()
        repo.get_active_for_user.return_value = existing

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo), pytest.raises(ConflictError):
            await create_challenge(session, challenger_id, ttl_minutes=10)


# ── Apply to Challenge ──


class TestApplyToChallenge:
    async def test_happy_path(self) -> None:
        session = AsyncMock()
        challenger_id = uuid.uuid4()
        applicant_id = uuid.uuid4()
        challenge_id = uuid.uuid4()

        challenge = _make_challenge_model(
            id=challenge_id,
            challenger_id=challenger_id,
            status=ChallengeStatus.OPEN,
            expires_at=datetime.now(tz=UTC) + timedelta(minutes=5),
        )

        applicant_model = _make_applicant_model(
            challenge_id=challenge_id,
            applicant_id=applicant_id,
        )

        challenge_repo = AsyncMock()
        challenge_repo.get_by_id.return_value = challenge

        applicant_repo = AsyncMock()
        applicant_repo.get_by_challenge_and_applicant.return_value = None
        applicant_repo.save.return_value = applicant_model

        with (
            patch(_PATCH_CHALLENGE_REPO, return_value=challenge_repo),
            patch(_PATCH_APPLICANT_REPO, return_value=applicant_repo),
        ):
            result = await apply_to_challenge(session, challenge_id, applicant_id)

        assert result.applicant_id == applicant_id

    async def test_not_found_expired(self) -> None:
        session = AsyncMock()
        challenge_id = uuid.uuid4()
        applicant_id = uuid.uuid4()

        challenge = _make_challenge_model(
            id=challenge_id,
            status=ChallengeStatus.OPEN,
            expires_at=datetime.now(tz=UTC) - timedelta(minutes=1),
        )

        repo = AsyncMock()
        repo.get_by_id.return_value = challenge

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo), pytest.raises(NotFoundError):
            await apply_to_challenge(session, challenge_id, applicant_id)

    async def test_self_apply(self) -> None:
        session = AsyncMock()
        challenger_id = uuid.uuid4()
        challenge_id = uuid.uuid4()

        challenge = _make_challenge_model(
            id=challenge_id,
            challenger_id=challenger_id,
            status=ChallengeStatus.OPEN,
            expires_at=datetime.now(tz=UTC) + timedelta(minutes=5),
        )

        repo = AsyncMock()
        repo.get_by_id.return_value = challenge

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo), pytest.raises(ValidationError):
            await apply_to_challenge(session, challenge_id, challenger_id)

    async def test_duplicate_application(self) -> None:
        session = AsyncMock()
        challenger_id = uuid.uuid4()
        applicant_id = uuid.uuid4()
        challenge_id = uuid.uuid4()

        challenge = _make_challenge_model(
            id=challenge_id,
            challenger_id=challenger_id,
            status=ChallengeStatus.OPEN,
            expires_at=datetime.now(tz=UTC) + timedelta(minutes=5),
        )

        challenge_repo = AsyncMock()
        challenge_repo.get_by_id.return_value = challenge

        applicant_repo = AsyncMock()
        applicant_repo.get_by_challenge_and_applicant.return_value = _make_applicant_model()

        with (
            patch(_PATCH_CHALLENGE_REPO, return_value=challenge_repo),
            patch(_PATCH_APPLICANT_REPO, return_value=applicant_repo),
            pytest.raises(ConflictError),
        ):
            await apply_to_challenge(session, challenge_id, applicant_id)

    async def test_not_found(self) -> None:
        session = AsyncMock()
        repo = AsyncMock()
        repo.get_by_id.return_value = None

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo), pytest.raises(NotFoundError):
            await apply_to_challenge(session, uuid.uuid4(), uuid.uuid4())


# ── Accept Applicant ──


class TestAcceptApplicant:
    async def test_happy_path(self) -> None:
        session = AsyncMock()
        challenger_id = uuid.uuid4()
        challenge_id = uuid.uuid4()
        applicant_entry_id = uuid.uuid4()
        applicant_user_id = uuid.uuid4()

        challenge = _make_challenge_model(
            id=challenge_id,
            challenger_id=challenger_id,
            status=ChallengeStatus.OPEN,
        )

        applicant = _make_applicant_model(
            id=applicant_entry_id,
            challenge_id=challenge_id,
            applicant_id=applicant_user_id,
        )

        challenge_repo = AsyncMock()
        challenge_repo.get_for_update.return_value = challenge

        applicant_repo = AsyncMock()
        applicant_repo.get_by_id.return_value = applicant
        applicant_repo.decline_all_except.return_value = [uuid.uuid4()]

        with (
            patch(_PATCH_CHALLENGE_REPO, return_value=challenge_repo),
            patch(_PATCH_APPLICANT_REPO, return_value=applicant_repo),
        ):
            _result_dto, accepted_uid, declined = await accept_applicant(
                session,
                challenge_id,
                applicant_entry_id,
                challenger_id,
            )

        assert challenge.status == ChallengeStatus.FIGHTING
        assert applicant.status == ApplicantStatus.ACCEPTED
        assert accepted_uid == applicant_user_id
        assert len(declined) == 1

    async def test_non_challenger(self) -> None:
        session = AsyncMock()
        challenge_id = uuid.uuid4()
        wrong_user = uuid.uuid4()

        challenge = _make_challenge_model(id=challenge_id, status=ChallengeStatus.OPEN)

        repo = AsyncMock()
        repo.get_for_update.return_value = challenge

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo), pytest.raises(ValidationError):
            await accept_applicant(session, challenge_id, uuid.uuid4(), wrong_user)

    async def test_non_open(self) -> None:
        session = AsyncMock()
        challenger_id = uuid.uuid4()
        challenge_id = uuid.uuid4()

        challenge = _make_challenge_model(
            id=challenge_id,
            challenger_id=challenger_id,
            status=ChallengeStatus.FIGHTING,
        )

        repo = AsyncMock()
        repo.get_for_update.return_value = challenge

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo), pytest.raises(ConflictError):
            await accept_applicant(session, challenge_id, uuid.uuid4(), challenger_id)


# ── Cancel Challenge ──


class TestCancelChallenge:
    async def test_happy_path(self) -> None:
        session = AsyncMock()
        challenger_id = uuid.uuid4()
        challenge_id = uuid.uuid4()

        challenge = _make_challenge_model(
            id=challenge_id,
            challenger_id=challenger_id,
            status=ChallengeStatus.OPEN,
        )

        repo = AsyncMock()
        repo.get_by_id.return_value = challenge

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo):
            await cancel_challenge(session, challenge_id, challenger_id)

        assert challenge.status == ChallengeStatus.CANCELLED

    async def test_non_challenger(self) -> None:
        session = AsyncMock()
        challenge = _make_challenge_model(status=ChallengeStatus.OPEN)

        repo = AsyncMock()
        repo.get_by_id.return_value = challenge

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo), pytest.raises(ValidationError):
            await cancel_challenge(session, challenge.id, uuid.uuid4())

    async def test_non_open(self) -> None:
        session = AsyncMock()
        challenger_id = uuid.uuid4()

        challenge = _make_challenge_model(
            challenger_id=challenger_id,
            status=ChallengeStatus.FIGHTING,
        )

        repo = AsyncMock()
        repo.get_by_id.return_value = challenge

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo), pytest.raises(ConflictError):
            await cancel_challenge(session, challenge.id, challenger_id)


# ── Get Challenge Detail ──


class TestGetChallengeDetail:
    async def test_happy_path(self) -> None:
        session = AsyncMock()
        challenger_id = uuid.uuid4()
        challenge_id = uuid.uuid4()

        applicant_model = MagicMock()
        applicant_model.id = uuid.uuid4()
        applicant_model.challenge_id = challenge_id
        applicant_model.applicant_id = uuid.uuid4()
        applicant_model.applicant = MagicMock(username="tester", display_name="Tester")
        applicant_model.status = ApplicantStatus.PENDING
        applicant_model.created_at = datetime.now(tz=UTC)

        challenge = _make_challenge_model(
            id=challenge_id,
            challenger_id=challenger_id,
            applicants=[applicant_model],
        )

        repo = AsyncMock()
        repo.get_with_applicants.return_value = challenge

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo):
            result = await get_challenge_detail(session, challenge_id, challenger_id)

        assert result.id == challenge_id
        assert len(result.applicants) == 1
        assert result.applicants[0].applicant_username == "tester"

    async def test_not_found(self) -> None:
        session = AsyncMock()
        repo = AsyncMock()
        repo.get_with_applicants.return_value = None

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo), pytest.raises(NotFoundError):
            await get_challenge_detail(session, uuid.uuid4(), uuid.uuid4())

    async def test_wrong_user(self) -> None:
        session = AsyncMock()
        challenge = _make_challenge_model()

        repo = AsyncMock()
        repo.get_with_applicants.return_value = challenge

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo), pytest.raises(NotFoundError):
            await get_challenge_detail(session, challenge.id, uuid.uuid4())
