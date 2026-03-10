import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.constants import TimePeriod
from src.db.base import SAModel, enum_values
from src.modules.evolution.constants import EvolutionTriggerType

if TYPE_CHECKING:
    from src.modules.creature_species.models import CreatureSpecies


class EvolutionTrigger(SAModel):
    __tablename__ = "evolution_triggers"
    __table_args__ = (UniqueConstraint("from_species_id", "to_species_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    from_species_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("creature_species.id", ondelete="CASCADE"),
        index=True,
    )
    to_species_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("creature_species.id", ondelete="CASCADE"),
    )
    trigger_type: Mapped[EvolutionTriggerType] = mapped_column(
        postgresql.ENUM(
            EvolutionTriggerType, name="evolutiontriggertype", create_type=False, values_callable=enum_values
        ),
    )
    trigger_value: Mapped[int | None] = mapped_column(Integer)
    trigger_item_slug: Mapped[str | None] = mapped_column(String(50))
    time_period: Mapped[TimePeriod | None] = mapped_column(
        postgresql.ENUM(TimePeriod, name="timeperiod", create_type=False, values_callable=enum_values),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    from_species: Mapped["CreatureSpecies"] = relationship(
        foreign_keys=[from_species_id],
        lazy="noload",
    )
    to_species: Mapped["CreatureSpecies"] = relationship(
        foreign_keys=[to_species_id],
        lazy="noload",
    )
