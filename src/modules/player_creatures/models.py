import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import SAModel, enum_values
from src.modules.player_creatures.constants import UnlockedMoveStatus

if TYPE_CHECKING:
    from src.modules.characters.models import PlayerCharacter
    from src.modules.creature_species.models import Ability, CreatureSpecies
    from src.modules.items.models import ItemTemplate


class PlayerCreature(SAModel):
    __tablename__ = "player_creatures"
    __table_args__ = (
        CheckConstraint("level >= 1", name="level_positive"),
        CheckConstraint("experience >= 0", name="experience_non_negative"),
        CheckConstraint("happiness >= 0 AND happiness <= 255", name="happiness_range"),
        CheckConstraint("current_hp >= 0", name="current_hp_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_characters.id", ondelete="RESTRICT"),
        index=True,
    )
    species_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("creature_species.id", ondelete="RESTRICT"),
        index=True,
    )
    nickname: Mapped[str | None] = mapped_column(String(50))
    gender: Mapped[str | None] = mapped_column(String(20))
    is_shiny: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    happiness: Mapped[int] = mapped_column(Integer, default=70, server_default="70")
    nature: Mapped[str] = mapped_column(String(20), default="hardy", server_default="hardy")
    level: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    experience: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    held_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("item_templates.id", ondelete="SET NULL"),
    )
    ability_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("abilities.id", ondelete="SET NULL"),
    )

    # Individual Values (0-31)
    iv_hp: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    iv_attack: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    iv_defense: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    iv_special_attack: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    iv_special_defense: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    iv_speed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # Effort Values (0-252)
    ev_hp: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ev_attack: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ev_defense: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ev_special_attack: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ev_special_defense: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ev_speed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    # Computed stats
    current_hp: Mapped[int] = mapped_column(Integer)
    max_hp: Mapped[int] = mapped_column(Integer)
    attack: Mapped[int] = mapped_column(Integer)
    defense: Mapped[int] = mapped_column(Integer)
    special_attack: Mapped[int] = mapped_column(Integer)
    special_defense: Mapped[int] = mapped_column(Integer)
    speed: Mapped[int] = mapped_column(Integer)

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    # Relationships
    owner_character: Mapped["PlayerCharacter"] = relationship(
        foreign_keys=[owner_character_id],
        lazy="noload",
    )
    species: Mapped["CreatureSpecies"] = relationship(
        foreign_keys=[species_id],
        lazy="noload",
    )
    held_item: Mapped["ItemTemplate | None"] = relationship(
        foreign_keys=[held_item_id],
        lazy="noload",
    )
    ability: Mapped["Ability | None"] = relationship(
        foreign_keys=[ability_id],
        lazy="noload",
    )
    nft: Mapped["CreatureNFT | None"] = relationship(
        back_populates="creature",
        uselist=False,
        lazy="noload",
    )
    breeding_info: Mapped["CreatureBreedingInfo | None"] = relationship(
        back_populates="creature",
        uselist=False,
        lazy="noload",
    )
    party_slot: Mapped["PartySlot | None"] = relationship(
        back_populates="creature",
        uselist=False,
        lazy="noload",
    )


class CreatureNFT(SAModel):
    __tablename__ = "creature_nfts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    creature_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_creatures.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    nft_address: Mapped[str] = mapped_column(String(128))
    nft_minted_at: Mapped[datetime | None] = mapped_column()
    catch_tx_hash: Mapped[str | None] = mapped_column(String(256))
    caught_on_chain_at: Mapped[datetime | None] = mapped_column()
    catch_battle_id: Mapped[uuid.UUID | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    creature: Mapped["PlayerCreature"] = relationship(
        back_populates="nft",
        lazy="noload",
    )


class CreatureBreedingInfo(SAModel):
    __tablename__ = "creature_breeding_info"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    creature_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_creatures.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    generation: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    breed_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_breed_time: Mapped[datetime | None] = mapped_column()
    parents_hash: Mapped[str | None] = mapped_column(String(256))
    pending_breed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    creature: Mapped["PlayerCreature"] = relationship(
        back_populates="breeding_info",
        lazy="noload",
    )


class PartySlot(SAModel):
    __tablename__ = "party_slots"
    __table_args__ = (
        UniqueConstraint("character_id", "slot"),
        UniqueConstraint("character_id", "creature_id"),
        CheckConstraint("slot >= 0 AND slot <= 5", name="slot_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_characters.id", ondelete="CASCADE"),
        index=True,
    )
    creature_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_creatures.id", ondelete="CASCADE"),
        index=True,
    )
    slot: Mapped[int] = mapped_column(Integer)

    creature: Mapped["PlayerCreature"] = relationship(
        back_populates="party_slot",
        lazy="noload",
    )


class StarterSpecies(SAModel):
    __tablename__ = "starter_species"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    species_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("creature_species.id", ondelete="CASCADE"),
        unique=True,
    )
    display_order: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")


class CreatureMove(SAModel):
    __tablename__ = "creature_moves"
    __table_args__ = (
        UniqueConstraint("creature_id", "slot"),
        UniqueConstraint("creature_id", "move_id"),
        CheckConstraint("slot >= 0 AND slot <= 3", name="slot_range"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    creature_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_creatures.id", ondelete="CASCADE"),
        index=True,
    )
    move_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("moves.id", ondelete="RESTRICT"),
    )
    slot: Mapped[int] = mapped_column(Integer)
    current_pp: Mapped[int] = mapped_column(Integer)
    max_pp: Mapped[int] = mapped_column(Integer)


class CreatureUnlockedMove(SAModel):
    __tablename__ = "creature_unlocked_moves"
    __table_args__ = (UniqueConstraint("creature_id", "move_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    creature_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_creatures.id", ondelete="CASCADE"),
        index=True,
    )
    move_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("moves.id", ondelete="RESTRICT"),
    )
    status: Mapped[UnlockedMoveStatus] = mapped_column(
        postgresql.ENUM(
            UnlockedMoveStatus,
            name="unlockedmovestatus",
            create_type=False,
            values_callable=enum_values,
        ),
        default=UnlockedMoveStatus.UNLOCKED,
        server_default="unlocked",
    )
    unlocked_at_level: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
