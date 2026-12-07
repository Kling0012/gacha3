"""ピックアップ（#381）とコンプの対象（#382）の列を足す。

足すだけ。既定は今までどおり（ピックアップなし・全部コンプの対象・倍率 2 倍）。down は列を消すだけ。

Revision ID: s2_prize_flags_001
Revises: target_tallies_001
Create Date: 2026-12-08 00:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "s2_prize_flags_001"
down_revision = "target_tallies_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("gacha_prizes") as b:
        b.add_column(sa.Column("is_pickup", sa.Boolean(), nullable=False, server_default=sa.false()))
        b.add_column(sa.Column("comp_eligible", sa.Boolean(), nullable=False, server_default=sa.true()))
    with op.batch_alter_table("gacha_sets") as b:
        b.add_column(sa.Column("pickup_rate", sa.Integer(), nullable=False, server_default="200"))


def downgrade() -> None:
    with op.batch_alter_table("gacha_sets") as b:
        b.drop_column("pickup_rate")
    with op.batch_alter_table("gacha_prizes") as b:
        b.drop_column("comp_eligible")
        b.drop_column("is_pickup")
