"""Add gacha draws

Revision ID: add_gacha_draws_001
Revises: add_gacha_point_settings_001
Create Date: 2026-11-18 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "add_gacha_draws_001"
down_revision: Union[str, None] = "add_gacha_point_settings_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "gacha_draws",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("gacha_set_id", sa.Integer(), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["gacha_set_id"], ["gacha_sets.id"]),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_gacha_draws_id"), "gacha_draws", ["id"], unique=False)
    op.create_index(op.f("ix_gacha_draws_gacha_set_id"), "gacha_draws", ["gacha_set_id"], unique=False)
    op.create_index(op.f("ix_gacha_draws_target_id"), "gacha_draws", ["target_id"], unique=False)
    op.add_column("gacha_rolls", sa.Column("draw_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_gacha_rolls_draw_id_gacha_draws",
        "gacha_rolls",
        "gacha_draws",
        ["draw_id"],
        ["id"],
    )
    op.create_index(op.f("ix_gacha_rolls_draw_id"), "gacha_rolls", ["draw_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_gacha_rolls_draw_id"), table_name="gacha_rolls")
    op.drop_constraint("fk_gacha_rolls_draw_id_gacha_draws", "gacha_rolls", type_="foreignkey")
    op.drop_column("gacha_rolls", "draw_id")
    op.drop_index(op.f("ix_gacha_draws_target_id"), table_name="gacha_draws")
    op.drop_index(op.f("ix_gacha_draws_gacha_set_id"), table_name="gacha_draws")
    op.drop_index(op.f("ix_gacha_draws_id"), table_name="gacha_draws")
    op.drop_table("gacha_draws")
