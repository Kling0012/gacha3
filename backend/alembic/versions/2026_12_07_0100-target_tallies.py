"""gacha_target_tallies: 端末からの取り込みの「記録から消えた分」の累計を開始値として持つ（#228）。

足すだけ（ガチャ・リスナーを消すと一緒に消える）。down は表を消すだけ。

Revision ID: target_tallies_001
Revises: draw_item_swap_001
Create Date: 2026-12-07 00:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "target_tallies_001"
down_revision = "draw_item_swap_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "gacha_target_tallies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("gacha_set_id", sa.Integer(), sa.ForeignKey("gacha_sets.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("target_id", sa.Integer(), sa.ForeignKey("targets.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("paid_rolls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("pt_spent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("haipos_used", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("prizes", sa.JSON(), nullable=False),
        sa.Column("source", sa.String(32), nullable=False, server_default="local_import"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("gacha_set_id", "target_id", name="uq_gacha_target_tallies_set_target"),
    )


def downgrade() -> None:
    op.drop_table("gacha_target_tallies")
