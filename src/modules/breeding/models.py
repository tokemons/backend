import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import SAModel, enum_values
from src.modules.breeding.constants import BreedingRequestStatus

if TYPE_CHECKING:
    from src.modules.characters.models import PlayerCharacter
    from src.modules.creature_species.models import CreatureSpecies
    from src.modules.player_creatures.models import PlayerCreature


class Egg(SAModel):
    __tablename__ = "eggs"
    __table_args__ = (Index("ix_eggs_owner_hatched", "owner_character_id", "hatched_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_characters.id", ondelete="CASCADE"),
        index=True,
    )
    mother_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("player_creatures.id", ondelete="SET NULL"),
    )
    father_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("player_creatures.id", ondelete="SET NULL"),
    )
    species_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("creature_species.id", ondelete="RESTRICT"),
        index=True,
    )
    current_steps: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    required_steps: Mapped[int] = mapped_column(Integer)
    inherited_moves: Mapped[list[str]] = mapped_column(postgresql.JSONB, default=list, server_default="[]")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    hatched_at: Mapped[datetime | None] = mapped_column()
    hatched_creature_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("player_creatures.id", ondelete="SET NULL"),
    )

    owner_character: Mapped["PlayerCharacter"] = relationship(
        foreign_keys=[owner_character_id],
        lazy="noload",
    )
    mother: Mapped["PlayerCreature | None"] = relationship(
        foreign_keys=[mother_id],
        lazy="noload",
    )
    father: Mapped["PlayerCreature | None"] = relationship(
        foreign_keys=[father_id],
        lazy="noload",
    )
    species: Mapped["CreatureSpecies"] = relationship(
        foreign_keys=[species_id],
        lazy="noload",
    )
    hatched_creature: Mapped["PlayerCreature | None"] = relationship(
        foreign_keys=[hatched_creature_id],
        lazy="noload",
    )


class BreedingRequest(SAModel):
    __tablename__ = "breeding_requests"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_characters.id", ondelete="CASCADE"),
        index=True,
    )
    sire_creature_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("player_creatures.id", ondelete="SET NULL"),
        index=True,
    )
    dam_creature_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("player_creatures.id", ondelete="SET NULL"),
        index=True,
    )
    breed_id: Mapped[str | None] = mapped_column(String(66), unique=True, index=True)
    tx_hash: Mapped[str | None] = mapped_column(String(66))
    status: Mapped[BreedingRequestStatus] = mapped_column(
        postgresql.ENUM(
            BreedingRequestStatus,
            name="breedingrequeststatus",
            create_type=False,
            values_callable=enum_values,
        ),
        default=BreedingRequestStatus.PENDING,
        index=True,
    )
    fee_paid: Mapped[int] = mapped_column(BigInteger)
    child_creature_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("player_creatures.id", ondelete="SET NULL"),
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column()

    character: Mapped["PlayerCharacter"] = relationship(
        foreign_keys=[character_id],
        lazy="noload",
    )
    sire_creature: Mapped["PlayerCreature | None"] = relationship(
        foreign_keys=[sire_creature_id],
        lazy="noload",
    )
    dam_creature: Mapped["PlayerCreature | None"] = relationship(
        foreign_keys=[dam_creature_id],
        lazy="noload",
    )
    child_creature: Mapped["PlayerCreature | None"] = relationship(
        foreign_keys=[child_creature_id],
        lazy="noload",
    )
