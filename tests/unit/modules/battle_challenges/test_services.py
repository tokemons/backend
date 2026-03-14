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
_PATCH_ASSERT_BATTLE_READY = "src.modules.battle_challenges.services._assert_battle_ready"
_PATCH_CHAR_REPO = "src.modules.characters.repositories.PlayerCharacterRepository"
_PATCH_PARTY_SLOT_REPO = "src.modules.player_creatures.repositories.PartySlotRepository"
_PATCH_CREATURE_REPO = "src.modules.player_creatures.repositories.PlayerCreatureRepository"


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

        with (
            patch(_PATCH_CHALLENGE_REPO, return_value=repo),
            patch(_PATCH_ASSERT_BATTLE_READY, new_callable=AsyncMock) as mock_ready,
        ):
            result = await create_challenge(session, challenger_id, ttl_minutes=10)

        assert result == expected
        repo.get_active_for_user.assert_awaited_once_with(challenger_id)
        repo.save.assert_awaited_once()
        mock_ready.assert_awaited_once_with(session, challenger_id)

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
            patch(_PATCH_ASSERT_BATTLE_READY, new_callable=AsyncMock),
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


# ── Create Battle from Challenge ──

_PATCH_GET_CHAR = "src.modules.characters.services.get_character_for_user"
_PATCH_PARTY_REPO = "src.modules.player_creatures.repositories.PartySlotRepository"
_PATCH_BATTLE_SERVICE = "src.modules.battles.services.battle_service"


class TestCreateBattleFromChallenge:
    async def test_happy_path_creates_battle_and_links_challenge(self) -> None:
        from src.modules.battle_challenges.services import create_battle_from_challenge

        session = AsyncMock()
        challenger_user = MagicMock()
        challenger_user.id = uuid.uuid4()

        applicant_user_id = uuid.uuid4()
        challenge = build_challenge_read_dto(challenger_id=challenger_user.id)

        challenger_char = MagicMock()
        challenger_char.id = uuid.uuid4()

        opponent_user = MagicMock()
        opponent_user.id = applicant_user_id

        opponent_char = MagicMock()
        opponent_char.id = uuid.uuid4()

        challenger_slot = MagicMock()
        challenger_slot.creature_id = uuid.uuid4()

        opponent_slot = MagicMock()
        opponent_slot.creature_id = uuid.uuid4()

        party_repo = AsyncMock()
        party_repo.get_by_slot.side_effect = [challenger_slot, opponent_slot]

        battle_result = MagicMock()
        battle_result.battle = MagicMock()
        battle_result.battle.id = uuid.uuid4()

        battle_svc = AsyncMock()
        battle_svc.start_battle = AsyncMock(return_value=battle_result)

        challenge_model = MagicMock()
        challenge_repo = AsyncMock()
        challenge_repo.get_by_id.return_value = challenge_model

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = opponent_user
        session.execute = AsyncMock(return_value=mock_result)

        battle_session_manager = MagicMock()

        with (
            patch(_PATCH_GET_CHAR, side_effect=[challenger_char, opponent_char]) as mock_get_char,
            patch(_PATCH_PARTY_REPO, return_value=party_repo),
            patch(_PATCH_BATTLE_SERVICE, battle_svc),
            patch(_PATCH_CHALLENGE_REPO, return_value=challenge_repo),
        ):
            result, init_id, opp_id = await create_battle_from_challenge(
                session,
                challenge,
                applicant_user_id,
                challenger_user,
                battle_session_manager,
            )

        assert result == battle_result
        assert init_id == challenger_char.id
        assert opp_id == opponent_char.id
        assert challenge_model.battle_id == battle_result.battle.id
        assert mock_get_char.await_count == 2

    async def test_raises_when_challenger_has_no_party(self) -> None:
        from src.modules.battle_challenges.services import create_battle_from_challenge

        session = AsyncMock()
        challenger_user = MagicMock()
        challenger_user.id = uuid.uuid4()

        challenge = build_challenge_read_dto(challenger_id=challenger_user.id)
        challenger_char = MagicMock()
        challenger_char.id = uuid.uuid4()

        party_repo = AsyncMock()
        party_repo.get_by_slot.return_value = None

        battle_session_manager = MagicMock()

        with (
            patch(_PATCH_GET_CHAR, return_value=challenger_char),
            patch(_PATCH_PARTY_REPO, return_value=party_repo),
            pytest.raises(ValidationError, match="Challenger has no creature"),
        ):
            await create_battle_from_challenge(
                session,
                challenge,
                uuid.uuid4(),
                challenger_user,
                battle_session_manager,
            )

    async def test_raises_when_opponent_user_not_found(self) -> None:
        from src.modules.battle_challenges.services import create_battle_from_challenge

        session = AsyncMock()
        challenger_user = MagicMock()
        challenger_user.id = uuid.uuid4()

        challenge = build_challenge_read_dto(challenger_id=challenger_user.id)
        challenger_char = MagicMock()
        challenger_char.id = uuid.uuid4()

        challenger_slot = MagicMock()
        challenger_slot.creature_id = uuid.uuid4()

        party_repo = AsyncMock()
        party_repo.get_by_slot.return_value = challenger_slot

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        session.execute = AsyncMock(return_value=mock_result)

        battle_session_manager = MagicMock()

        with (
            patch(_PATCH_GET_CHAR, return_value=challenger_char),
            patch(_PATCH_PARTY_REPO, return_value=party_repo),
            pytest.raises(NotFoundError, match="Opponent user not found"),
        ):
            await create_battle_from_challenge(
                session,
                challenge,
                uuid.uuid4(),
                challenger_user,
                battle_session_manager,
            )

    async def test_raises_when_opponent_has_no_party(self) -> None:
        from src.modules.battle_challenges.services import create_battle_from_challenge

        session = AsyncMock()
        challenger_user = MagicMock()
        challenger_user.id = uuid.uuid4()

        applicant_user_id = uuid.uuid4()
        challenge = build_challenge_read_dto(challenger_id=challenger_user.id)

        challenger_char = MagicMock()
        challenger_char.id = uuid.uuid4()

        opponent_user = MagicMock()
        opponent_char = MagicMock()
        opponent_char.id = uuid.uuid4()

        challenger_slot = MagicMock()
        challenger_slot.creature_id = uuid.uuid4()

        party_repo = AsyncMock()
        party_repo.get_by_slot.side_effect = [challenger_slot, None]

        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = opponent_user
        session.execute = AsyncMock(return_value=mock_result)

        battle_session_manager = MagicMock()

        with (
            patch(_PATCH_GET_CHAR, side_effect=[challenger_char, opponent_char]),
            patch(_PATCH_PARTY_REPO, return_value=party_repo),
            pytest.raises(ValidationError, match="Opponent has no creature"),
        ):
            await create_battle_from_challenge(
                session,
                challenge,
                applicant_user_id,
                challenger_user,
                battle_session_manager,
            )


# ── find_or_create_challenge (lines 61-72) ──


class TestFindOrCreateChallenge:
    async def test_returns_existing_challenge(self) -> None:
        """Lines 63-65: existing open challenge is returned as DTO."""
        from src.modules.battle_challenges.services import find_or_create_challenge

        session = AsyncMock()
        challenger_id = uuid.uuid4()
        existing = _make_challenge_model(challenger_id=challenger_id)

        repo = AsyncMock()
        repo.get_active_for_user.return_value = existing

        expected = build_challenge_read_dto(challenger_id=challenger_id)
        with (
            patch(_PATCH_CHALLENGE_REPO, return_value=repo),
            patch(
                "src.modules.battle_challenges.dto.BattleChallengeReadDTO.model_validate",
                return_value=expected,
            ),
        ):
            result = await find_or_create_challenge(session, challenger_id, ttl_minutes=10)

        assert result == expected
        repo.save.assert_not_awaited()

    async def test_creates_when_none_exists(self) -> None:
        """Lines 67-72: no existing challenge, creates new one."""
        from src.modules.battle_challenges.services import find_or_create_challenge

        session = AsyncMock()
        challenger_id = uuid.uuid4()
        expected = build_challenge_read_dto(challenger_id=challenger_id)

        repo = AsyncMock()
        repo.get_active_for_user.return_value = None
        repo.save.return_value = expected

        with (
            patch(_PATCH_CHALLENGE_REPO, return_value=repo),
            patch(_PATCH_ASSERT_BATTLE_READY, new_callable=AsyncMock),
        ):
            result = await find_or_create_challenge(session, challenger_id, ttl_minutes=10)

        assert result == expected
        repo.save.assert_awaited_once()


# ── accept_applicant edge cases (lines 125-126, 140-141) ──


class TestAcceptApplicantEdgeCases:
    async def test_challenge_not_found_raises(self) -> None:
        """Lines 124-126: challenge not found raises NotFoundError."""
        session = AsyncMock()
        repo = AsyncMock()
        repo.get_for_update.return_value = None

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo), pytest.raises(NotFoundError):
            await accept_applicant(session, uuid.uuid4(), uuid.uuid4(), uuid.uuid4())

    async def test_applicant_not_found_raises(self) -> None:
        """Lines 139-141: applicant not found raises NotFoundError."""
        session = AsyncMock()
        challenger_id = uuid.uuid4()
        challenge_id = uuid.uuid4()

        challenge = _make_challenge_model(
            id=challenge_id,
            challenger_id=challenger_id,
            status=ChallengeStatus.OPEN,
        )

        challenge_repo = AsyncMock()
        challenge_repo.get_for_update.return_value = challenge

        applicant_repo = AsyncMock()
        applicant_repo.get_by_id.return_value = None

        with (
            patch(_PATCH_CHALLENGE_REPO, return_value=challenge_repo),
            patch(_PATCH_APPLICANT_REPO, return_value=applicant_repo),
            pytest.raises(NotFoundError, match="Applicant not found"),
        ):
            await accept_applicant(session, challenge_id, uuid.uuid4(), challenger_id)

    async def test_applicant_wrong_challenge_raises(self) -> None:
        """Lines 139-141: applicant belongs to different challenge."""
        session = AsyncMock()
        challenger_id = uuid.uuid4()
        challenge_id = uuid.uuid4()

        challenge = _make_challenge_model(
            id=challenge_id,
            challenger_id=challenger_id,
            status=ChallengeStatus.OPEN,
        )

        # Applicant belongs to a different challenge
        applicant = _make_applicant_model(challenge_id=uuid.uuid4())

        challenge_repo = AsyncMock()
        challenge_repo.get_for_update.return_value = challenge

        applicant_repo = AsyncMock()
        applicant_repo.get_by_id.return_value = applicant

        with (
            patch(_PATCH_CHALLENGE_REPO, return_value=challenge_repo),
            patch(_PATCH_APPLICANT_REPO, return_value=applicant_repo),
            pytest.raises(NotFoundError, match="Applicant not found"),
        ):
            await accept_applicant(session, challenge_id, applicant.id, challenger_id)


# ── cancel_challenge edge case (lines 165-166) ──


class TestCancelChallengeEdgeCases:
    async def test_not_found_raises(self) -> None:
        """Lines 164-166: challenge not found raises NotFoundError."""
        session = AsyncMock()
        repo = AsyncMock()
        repo.get_by_id.return_value = None

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo), pytest.raises(NotFoundError):
            await cancel_challenge(session, uuid.uuid4(), uuid.uuid4())


# ── get_my_challenges (lines 229-230) ──


class TestGetMyChallenges:
    async def test_delegates_to_repo(self) -> None:
        """Lines 229-230: delegates to repo.get_paginated_for_user."""
        from src.modules.battle_challenges.services import get_my_challenges

        session = AsyncMock()
        user_id = uuid.uuid4()
        mock_paginated = MagicMock()

        repo = AsyncMock()
        repo.get_paginated_for_user.return_value = mock_paginated

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo):
            result = await get_my_challenges(session, user_id, limit=10, offset=5)

        repo.get_paginated_for_user.assert_awaited_once_with(user_id, limit=10, offset=5)
        assert result is mock_paginated


# ── resolve_user_by_telegram_id (lines 235-237) ──

_PATCH_USER_MODEL = "src.modules.battle_challenges.services.UserModel"


class TestResolveUserByTelegramId:
    async def test_returns_user_when_found(self) -> None:
        """Lines 235-237: returns user from DB query."""
        from src.modules.battle_challenges.services import resolve_user_by_telegram_id

        session = AsyncMock()
        user = MagicMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = user
        session.execute = AsyncMock(return_value=mock_result)

        result = await resolve_user_by_telegram_id(session, 12345)

        assert result is user
        session.execute.assert_awaited_once()

    async def test_returns_none_when_not_found(self) -> None:
        """Lines 235-237: returns None when user not found."""
        from src.modules.battle_challenges.services import resolve_user_by_telegram_id

        session = AsyncMock()
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        session.execute = AsyncMock(return_value=mock_result)

        result = await resolve_user_by_telegram_id(session, 99999)

        assert result is None


# ── _assert_battle_ready ──


class TestAssertBattleReady:
    async def test_no_character_raises(self) -> None:
        from src.modules.battle_challenges.services import _assert_battle_ready

        session = AsyncMock()
        char_repo = AsyncMock()
        char_repo.get_by_user_id.return_value = None

        with (
            patch(_PATCH_CHAR_REPO, return_value=char_repo),
            pytest.raises(ValidationError, match="You need a character"),
        ):
            await _assert_battle_ready(session, uuid.uuid4())

    async def test_no_party_slot_raises(self) -> None:
        from src.modules.battle_challenges.services import _assert_battle_ready

        session = AsyncMock()
        character = MagicMock()
        character.id = uuid.uuid4()

        char_repo = AsyncMock()
        char_repo.get_by_user_id.return_value = character

        party_repo = AsyncMock()
        party_repo.get_by_slot.return_value = None

        with (
            patch(_PATCH_CHAR_REPO, return_value=char_repo),
            patch(_PATCH_PARTY_SLOT_REPO, return_value=party_repo),
            pytest.raises(ValidationError, match="You need a creature in your party"),
        ):
            await _assert_battle_ready(session, uuid.uuid4())

    async def test_dead_creature_raises(self) -> None:
        from src.modules.battle_challenges.services import _assert_battle_ready

        session = AsyncMock()
        character = MagicMock()
        character.id = uuid.uuid4()

        char_repo = AsyncMock()
        char_repo.get_by_user_id.return_value = character

        slot = MagicMock()
        slot.creature_id = uuid.uuid4()

        party_repo = AsyncMock()
        party_repo.get_by_slot.return_value = slot

        creature = MagicMock()
        creature.current_hp = 0

        creature_repo = AsyncMock()
        creature_repo.get_by_id.return_value = creature

        with (
            patch(_PATCH_CHAR_REPO, return_value=char_repo),
            patch(_PATCH_PARTY_SLOT_REPO, return_value=party_repo),
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
            pytest.raises(ValidationError, match="Your lead creature must be alive"),
        ):
            await _assert_battle_ready(session, uuid.uuid4())

    async def test_happy_path(self) -> None:
        from src.modules.battle_challenges.services import _assert_battle_ready

        session = AsyncMock()
        character = MagicMock()
        character.id = uuid.uuid4()

        char_repo = AsyncMock()
        char_repo.get_by_user_id.return_value = character

        slot = MagicMock()
        slot.creature_id = uuid.uuid4()

        party_repo = AsyncMock()
        party_repo.get_by_slot.return_value = slot

        creature = MagicMock()
        creature.current_hp = 20

        creature_repo = AsyncMock()
        creature_repo.get_by_id.return_value = creature

        with (
            patch(_PATCH_CHAR_REPO, return_value=char_repo),
            patch(_PATCH_PARTY_SLOT_REPO, return_value=party_repo),
            patch(_PATCH_CREATURE_REPO, return_value=creature_repo),
        ):
            # Should not raise
            await _assert_battle_ready(session, uuid.uuid4())


# ── set_inline_message_id ──


class TestSetInlineMessageId:
    async def test_sets_inline_message_id_when_not_already_set(self) -> None:
        from src.modules.battle_challenges.services import set_inline_message_id

        session = AsyncMock()
        challenge_id = uuid.uuid4()

        challenge = _make_challenge_model(id=challenge_id, inline_message_id=None)

        repo = AsyncMock()
        repo.get_by_id.return_value = challenge

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo):
            await set_inline_message_id(session, challenge_id, "new_msg_id")

        assert challenge.inline_message_id == "new_msg_id"

    async def test_skips_when_already_set(self) -> None:
        from src.modules.battle_challenges.services import set_inline_message_id

        session = AsyncMock()
        challenge_id = uuid.uuid4()

        challenge = _make_challenge_model(id=challenge_id, inline_message_id="existing_msg_id")

        repo = AsyncMock()
        repo.get_by_id.return_value = challenge

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo):
            await set_inline_message_id(session, challenge_id, "new_msg_id")

        assert challenge.inline_message_id == "existing_msg_id"

    async def test_skips_when_challenge_not_found(self) -> None:
        from src.modules.battle_challenges.services import set_inline_message_id

        session = AsyncMock()

        repo = AsyncMock()
        repo.get_by_id.return_value = None

        with patch(_PATCH_CHALLENGE_REPO, return_value=repo):
            # Should not raise
            await set_inline_message_id(session, uuid.uuid4(), "msg_id")
