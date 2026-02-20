"""
convert_varchar_to_enum_types

Revision ID: d104892d9777
Revises: 457368525ea4
Date: 2026-02-20 09:52:20.514935+00:00
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "d104892d9777"
down_revision = "457368525ea4"
branch_labels = None
depends_on = None

creaturetype_enum = postgresql.ENUM(
    "normal", "fire", "water", "electric", "grass", "ice",
    "fighting", "poison", "ground", "flying", "psychic", "bug",
    "rock", "ghost", "dragon", "dark", "steel", "fairy",
    name="creaturetype",
)

abilityeffecttype_enum = postgresql.ENUM(
    "low_hp_type_boost", "type_immunity", "on_entry_stat_change",
    "weather_speed_boost", "contact_damage", "status_immunity", "stat_boost",
    name="abilityeffecttype",
)


def upgrade() -> None:
    creaturetype_enum.create(op.get_bind(), checkfirst=True)
    abilityeffecttype_enum.create(op.get_bind(), checkfirst=True)

    op.execute(
        "ALTER TABLE abilities "
        "ALTER COLUMN effect_type TYPE abilityeffecttype "
        "USING effect_type::abilityeffecttype"
    )
    op.execute(
        "ALTER TABLE creature_species "
        "ALTER COLUMN primary_type TYPE creaturetype "
        "USING primary_type::creaturetype"
    )
    op.execute(
        "ALTER TABLE creature_species "
        "ALTER COLUMN secondary_type TYPE creaturetype "
        "USING secondary_type::creaturetype"
    )


def downgrade() -> None:
    op.alter_column(
        "creature_species", "secondary_type",
        existing_type=creaturetype_enum,
        type_=sa.VARCHAR(length=20),
        existing_nullable=True,
    )
    op.alter_column(
        "creature_species", "primary_type",
        existing_type=creaturetype_enum,
        type_=sa.VARCHAR(length=20),
        existing_nullable=False,
    )
    op.alter_column(
        "abilities", "effect_type",
        existing_type=abilityeffecttype_enum,
        type_=sa.VARCHAR(length=50),
        existing_nullable=False,
    )
    abilityeffecttype_enum.drop(op.get_bind(), checkfirst=True)
    creaturetype_enum.drop(op.get_bind(), checkfirst=True)
