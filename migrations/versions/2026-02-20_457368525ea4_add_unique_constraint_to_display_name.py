"""
add_unique_constraint_to_display_name

Revision ID: 457368525ea4
Revises: 74878b38b020
Date: 2026-02-20 09:05:16.221001+00:00
"""

from alembic import op

revision = "457368525ea4"
down_revision = "74878b38b020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        op.f("player_characters_display_name_key"), "player_characters", ["display_name"]
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("player_characters_display_name_key"), "player_characters", type_="unique"
    )
