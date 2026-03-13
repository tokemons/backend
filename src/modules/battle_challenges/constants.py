from enum import StrEnum


class ChallengeStatus(StrEnum):
    OPEN = "open"
    FIGHTING = "fighting"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class ApplicantStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
