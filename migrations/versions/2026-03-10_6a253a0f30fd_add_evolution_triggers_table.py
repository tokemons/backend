"""
add_evolution_triggers_table

Revision ID: 6a253a0f30fd
Revises: 1910f05dd064
Date: 2026-03-10 22:38:21.591951+00:00
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "6a253a0f30fd"
down_revision = "1910f05dd064"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create PG ENUM types
    evolutiontriggertype = postgresql.ENUM(
        "level",
        "item",
        "trade",
        "happiness",
        "time_of_day",
        name="evolutiontriggertype",
        create_type=False,
    )
    evolutiontriggertype.create(op.get_bind(), checkfirst=True)

    timeperiod = postgresql.ENUM(
        "dawn",
        "day",
        "dusk",
        "night",
        name="timeperiod",
        create_type=False,
    )
    timeperiod.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "evolution_triggers",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("from_species_id", sa.UUID(), nullable=False),
        sa.Column("to_species_id", sa.UUID(), nullable=False),
        sa.Column(
            "trigger_type",
            postgresql.ENUM(
                "level",
                "item",
                "trade",
                "happiness",
                "time_of_day",
                name="evolutiontriggertype",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("trigger_value", sa.Integer(), nullable=True),
        sa.Column("trigger_item_slug", sa.String(length=50), nullable=True),
        sa.Column(
            "time_period",
            postgresql.ENUM("dawn", "day", "dusk", "night", name="timeperiod", create_type=False),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["from_species_id"],
            ["creature_species.id"],
            name=op.f("evolution_triggers_from_species_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["to_species_id"],
            ["creature_species.id"],
            name=op.f("evolution_triggers_to_species_id_fkey"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("evolution_triggers_pkey")),
        sa.UniqueConstraint(
            "from_species_id",
            "to_species_id",
            name=op.f("evolution_triggers_from_species_id_to_species_id_key"),
        ),
    )
    op.create_index(
        op.f("evolution_triggers_from_species_id_idx"),
        "evolution_triggers",
        ["from_species_id"],
        unique=False,
    )
    # ### end Alembic commands ###


def downgrade() -> None:
    op.drop_index(op.f("evolution_triggers_from_species_id_idx"), table_name="evolution_triggers")
    op.drop_table("evolution_triggers")

    # Drop PG ENUM types
    postgresql.ENUM(name="evolutiontriggertype").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="timeperiod").drop(op.get_bind(), checkfirst=True)
