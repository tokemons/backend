from enum import StrEnum


class ChallengeStatus(StrEnum):
    OPEN = "open"
    FIGHTING = "fighting"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    COMPLETED = "completed"


class ApplicantStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
