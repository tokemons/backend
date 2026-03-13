import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import SAModel, enum_values
from src.modules.battle_challenges.constants import ApplicantStatus, ChallengeStatus

if TYPE_CHECKING:
    from src.modules.auth.models import User


class BattleChallenge(SAModel):
    __tablename__ = "battle_challenges"
    __table_args__ = (Index("battle_challenges_challenger_id_status_idx", "challenger_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    challenger_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
    )
    status: Mapped[ChallengeStatus] = mapped_column(
        postgresql.ENUM(ChallengeStatus, name="challengestatus", create_type=False, values_callable=enum_values),
        default=ChallengeStatus.OPEN,
        server_default=ChallengeStatus.OPEN.value,
    )
    inline_message_id: Mapped[str | None] = mapped_column(String(128))
    battle_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("battles.id", ondelete="SET NULL"),
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column()
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    challenger: Mapped["User"] = relationship(
        foreign_keys=[challenger_id],
        lazy="noload",
    )
    applicants: Mapped[list["BattleChallengeApplicant"]] = relationship(
        back_populates="challenge",
        cascade="all, delete-orphan",
        lazy="noload",
    )


class BattleChallengeApplicant(SAModel):
    __tablename__ = "battle_challenge_applicants"
    __table_args__ = (UniqueConstraint("challenge_id", "applicant_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    challenge_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("battle_challenges.id", ondelete="CASCADE"),
        index=True,
    )
    applicant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
    )
    status: Mapped[ApplicantStatus] = mapped_column(
        postgresql.ENUM(ApplicantStatus, name="applicantstatus", create_type=False, values_callable=enum_values),
        default=ApplicantStatus.PENDING,
        server_default=ApplicantStatus.PENDING.value,
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    challenge: Mapped["BattleChallenge"] = relationship(
        back_populates="applicants",
        lazy="noload",
    )
    applicant: Mapped["User"] = relationship(
        foreign_keys=[applicant_id],
        lazy="noload",
    )
