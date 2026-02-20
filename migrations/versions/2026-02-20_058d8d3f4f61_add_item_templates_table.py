"""
add_item_templates_table

Revision ID: 058d8d3f4f61
Revises: 91adffeea9d0
Date: 2026-02-20 00:59:17.271290+00:00
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "058d8d3f4f61"
down_revision = "91adffeea9d0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "item_templates",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("slug", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("item_type", sa.String(length=20), server_default="misc", nullable=False),
        sa.Column("stackable", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("max_stack", sa.Integer(), nullable=True),
        sa.Column("base_buy_price", sa.Integer(), server_default="0", nullable=False),
        sa.Column("base_sell_price", sa.Integer(), server_default="0", nullable=False),
        sa.Column("effect_type", sa.String(length=30), server_default="none", nullable=False),
        sa.Column("effect_value", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_tradeable", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("item_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("external_asset_type", sa.String(length=30), nullable=True),
        sa.Column("external_asset_id", sa.String(length=100), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("item_templates_pkey")),
    )
    op.create_index(op.f("item_templates_slug_idx"), "item_templates", ["slug"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("item_templates_slug_idx"), table_name="item_templates")
    op.drop_table("item_templates")
