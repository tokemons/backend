"""
rename pokedex_number to tokedex_number

Revision ID: 3601f4dce2c6
Revises: 229de2248a36
Date: 2026-03-13 12:00:00.000000+00:00
"""

from alembic import op

revision = "3601f4dce2c6"
down_revision = "229de2248a36"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("creature_species", "pokedex_number", new_column_name="tokedex_number")
    op.execute("ALTER INDEX creature_species_pokedex_number_idx RENAME TO creature_species_tokedex_number_idx")


def downgrade() -> None:
    op.execute("ALTER INDEX creature_species_tokedex_number_idx RENAME TO creature_species_pokedex_number_idx")
    op.alter_column("creature_species", "tokedex_number", new_column_name="pokedex_number")
