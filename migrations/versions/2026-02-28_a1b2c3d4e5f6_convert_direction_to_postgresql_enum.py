"""
convert_direction_to_postgresql_enum

Revision ID: a1b2c3d4e5f6
Revises: 21d68bddd266
Date: 2026-02-28 00:00:00.000000+00:00
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1b2c3d4e5f6"
down_revision = "21d68bddd266"
branch_labels = None
depends_on = None

direction_type_enum = postgresql.ENUM(
    "up",
    "down",
    "left",
    "right",
    name="direction_type",
)


def upgrade() -> None:
    direction_type_enum.create(op.get_bind(), checkfirst=True)
    # Drop default before type change (VARCHAR default can't cast to ENUM)
    op.execute("ALTER TABLE player_characters ALTER COLUMN direction DROP DEFAULT")
    op.execute(
        "ALTER TABLE player_characters " "ALTER COLUMN direction TYPE direction_type " "USING direction::direction_type"
    )
    # Restore default as ENUM value
    op.execute("ALTER TABLE player_characters ALTER COLUMN direction SET DEFAULT 'down'")


def downgrade() -> None:
    op.execute("ALTER TABLE player_characters ALTER COLUMN direction DROP DEFAULT")
    op.alter_column(
        "player_characters",
        "direction",
        existing_type=direction_type_enum,
        type_=sa.VARCHAR(length=10),
        existing_nullable=False,
    )
    op.execute("ALTER TABLE player_characters ALTER COLUMN direction SET DEFAULT 'down'")
    direction_type_enum.drop(op.get_bind(), checkfirst=True)
