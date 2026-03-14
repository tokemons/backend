"""
add completed challenge status

Revision ID: 57abcc9308f9
Revises: 8dc6b3b52c0a
Date: 2026-03-14 10:36:26.493289+00:00
"""

from alembic import op

revision = "57abcc9308f9"
down_revision = "8dc6b3b52c0a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE challengestatus ADD VALUE IF NOT EXISTS 'completed'")


def downgrade() -> None:
    # PostgreSQL does not support removing values from an ENUM type.
    # A full type recreation would be needed, which is not safe in production.
    pass
