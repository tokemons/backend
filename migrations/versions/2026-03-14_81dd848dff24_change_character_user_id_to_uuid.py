"""
change character user_id from public_key(string) to users.id(uuid)

Revision ID: 81dd848dff24
Revises: 57abcc9308f9
Date: 2026-03-14 14:00:00.000000+00:00
"""

import sqlalchemy as sa
from alembic import op

revision = "81dd848dff24"
down_revision = "57abcc9308f9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Add temporary nullable UUID column
    op.add_column("player_characters", sa.Column("user_uuid", sa.Uuid(), nullable=True))

    # 2. Populate from users table join
    op.execute(
        "UPDATE player_characters SET user_uuid = users.id "
        "FROM users WHERE player_characters.user_id = users.public_key"
    )

    # 3. Safety check (will fail if any rows have NULL user_uuid)
    op.execute(
        "DO $$ BEGIN "
        "IF (SELECT count(*) FROM player_characters WHERE user_uuid IS NULL) > 0 THEN "
        "RAISE EXCEPTION 'Not all player_characters could be mapped to users.id'; "
        "END IF; "
        "END $$"
    )

    # 4. Drop old FK constraint and unique index on user_id
    op.drop_constraint("player_characters_user_id_fkey", "player_characters", type_="foreignkey")
    op.drop_index("player_characters_user_id_idx", table_name="player_characters")

    # 5. Drop old column
    op.drop_column("player_characters", "user_id")

    # 6. Rename user_uuid → user_id
    op.alter_column("player_characters", "user_uuid", new_column_name="user_id")

    # 7. Set NOT NULL
    op.alter_column("player_characters", "user_id", nullable=False)

    # 8. Create new FK → users.id
    op.create_foreign_key(
        "player_characters_user_id_fkey",
        "player_characters",
        "users",
        ["user_id"],
        ["id"],
    )

    # 9. Create unique index
    op.create_index("player_characters_user_id_idx", "player_characters", ["user_id"], unique=True)


def downgrade() -> None:
    # Reverse: UUID → String via join on users.public_key
    op.add_column("player_characters", sa.Column("user_public_key", sa.String(64), nullable=True))

    op.execute(
        "UPDATE player_characters SET user_public_key = users.public_key "
        "FROM users WHERE player_characters.user_id = users.id"
    )

    op.drop_constraint("player_characters_user_id_fkey", "player_characters", type_="foreignkey")
    op.drop_index("player_characters_user_id_idx", table_name="player_characters")

    op.drop_column("player_characters", "user_id")
    op.alter_column("player_characters", "user_public_key", new_column_name="user_id")
    op.alter_column("player_characters", "user_id", nullable=False, type_=sa.String(64))

    op.create_foreign_key(
        "player_characters_user_id_fkey",
        "player_characters",
        "users",
        ["user_id"],
        ["public_key"],
    )
    op.create_index("player_characters_user_id_idx", "player_characters", ["user_id"], unique=True)
