from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from src.modules.battle_challenges.constants import ApplicantStatus, ChallengeStatus
from src.modules.battle_challenges.dto import (
    ApplicantReadDTO,
    BattleChallengeReadDTO,
)


def build_challenge_read_dto(**overrides: Any) -> BattleChallengeReadDTO:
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
    }
    defaults.update(overrides)
    return BattleChallengeReadDTO(**defaults)


def build_applicant_read_dto(**overrides: Any) -> ApplicantReadDTO:
    now = datetime.now(tz=UTC)
    defaults: dict[str, Any] = {
        "id": uuid.uuid4(),
        "challenge_id": uuid.uuid4(),
        "applicant_id": uuid.uuid4(),
        "applicant_username": None,
        "applicant_display_name": None,
        "status": ApplicantStatus.PENDING,
        "created_at": now,
    }
    defaults.update(overrides)
    return ApplicantReadDTO(**defaults)
