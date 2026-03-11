import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import SAModel

if TYPE_CHECKING:
    from src.modules.npcs.models import NPC


class QuestTemplate(SAModel):
    __tablename__ = "quest_templates"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    short_description: Mapped[str] = mapped_column(String(500), default="", server_default="")
    quest_type: Mapped[str] = mapped_column(String(20), default="one_time", server_default="one_time")
    prerequisites: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    branch_info: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    chain_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    quest_giver_npc_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("npcs.id", ondelete="SET NULL"),
        index=True,
    )
    turn_in_npc_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("npcs.id", ondelete="SET NULL"),
    )
    auto_start_trigger: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    repeat_cooldown_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_completions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    quest_giver_npc: Mapped["NPC | None"] = relationship(
        foreign_keys=[quest_giver_npc_id],
        lazy="noload",
    )
    turn_in_npc: Mapped["NPC | None"] = relationship(
        foreign_keys=[turn_in_npc_id],
        lazy="noload",
    )
    steps: Mapped[list["QuestStep"]] = relationship(
        back_populates="quest_template",
        lazy="noload",
        cascade="all, delete-orphan",
    )
    rewards: Mapped[list["QuestReward"]] = relationship(
        back_populates="quest_template",
        lazy="noload",
        cascade="all, delete-orphan",
    )


class QuestStep(SAModel):
    __tablename__ = "quest_steps"
    __table_args__ = (Index("ix_quest_steps_quest_order", "quest_id", "step_order"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    quest_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("quest_templates.id", ondelete="CASCADE"),
        index=True,
    )
    step_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    description: Mapped[str] = mapped_column(String(500))
    hint: Mapped[str | None] = mapped_column(String(500), nullable=True)
    trigger_event_type: Mapped[str] = mapped_column(String(50))
    trigger_conditions: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    required_count: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    is_optional: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")

    quest_template: Mapped["QuestTemplate"] = relationship(
        back_populates="steps",
        lazy="noload",
    )


class QuestReward(SAModel):
    __tablename__ = "quest_rewards"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    quest_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("quest_templates.id", ondelete="CASCADE"),
        index=True,
    )
    reward_type: Mapped[str] = mapped_column(String(20))
    currency_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    currency_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    item_template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("item_templates.id", ondelete="SET NULL"),
        nullable=True,
    )
    item_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    creature_species_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("creature_species.id", ondelete="SET NULL"),
        nullable=True,
    )
    creature_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    branch_id: Mapped[str | None] = mapped_column(String(50), nullable=True)

    quest_template: Mapped["QuestTemplate"] = relationship(
        back_populates="rewards",
        lazy="noload",
    )


class PlayerQuest(SAModel):
    __tablename__ = "player_quests"
    __table_args__ = (
        Index("ix_player_quests_char_quest", "character_id", "quest_id"),
        Index("ix_player_quests_char_status", "character_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_characters.id", ondelete="CASCADE"),
        index=True,
    )
    quest_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("quest_templates.id", ondelete="CASCADE"),
        index=True,
    )
    status: Mapped[str] = mapped_column(String(20), default="in_progress", server_default="in_progress")
    selected_branch_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    completion_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_completed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())

    quest_template: Mapped["QuestTemplate"] = relationship(
        lazy="noload",
    )
    steps: Mapped[list["PlayerQuestStep"]] = relationship(
        back_populates="player_quest",
        lazy="noload",
        cascade="all, delete-orphan",
    )


class PlayerQuestStep(SAModel):
    __tablename__ = "player_quest_steps"
    __table_args__ = (UniqueConstraint("player_quest_id", "quest_step_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    player_quest_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("player_quests.id", ondelete="CASCADE"),
        index=True,
    )
    quest_step_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("quest_steps.id", ondelete="CASCADE"),
        index=True,
    )
    current_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    completed_at: Mapped[datetime | None] = mapped_column(nullable=True)

    player_quest: Mapped["PlayerQuest"] = relationship(
        back_populates="steps",
        lazy="noload",
    )
    quest_step: Mapped["QuestStep"] = relationship(
        lazy="noload",
    )
