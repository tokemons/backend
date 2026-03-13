import uuid
from datetime import datetime

from src.core.types.dto import BaseDTO
from src.modules.battle_challenges.constants import ApplicantStatus, ChallengeStatus


class BattleChallengeCreateDTO(BaseDTO):
    challenger_id: uuid.UUID
    expires_at: datetime


class BattleChallengeReadDTO(BaseDTO):
    id: uuid.UUID
    challenger_id: uuid.UUID
    status: ChallengeStatus
    inline_message_id: str | None
    battle_id: uuid.UUID | None
    created_at: datetime
    expires_at: datetime
    updated_at: datetime


class ApplicantCreateDTO(BaseDTO):
    challenge_id: uuid.UUID
    applicant_id: uuid.UUID


class ApplicantReadDTO(BaseDTO):
    id: uuid.UUID
    challenge_id: uuid.UUID
    applicant_id: uuid.UUID
    applicant_username: str | None = None
    applicant_display_name: str | None = None
    status: ApplicantStatus
    created_at: datetime


class BattleChallengeDetailDTO(BaseDTO):
    id: uuid.UUID
    challenger_id: uuid.UUID
    status: ChallengeStatus
    battle_id: uuid.UUID | None
    created_at: datetime
    expires_at: datetime
    applicants: list[ApplicantReadDTO]


class BattleChallengeListDTO(BaseDTO):
    id: uuid.UUID
    status: ChallengeStatus
    created_at: datetime
    expires_at: datetime
    applicant_count: int
