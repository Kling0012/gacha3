"""天井の累計に配ポスの無料分を含める設定を足す。

既存のガチャは数えない（#124 の動きを維持）。

Revision ID: pity_counts_free_001
Revises: x1_draw_links_001
Create Date: 2026-12-16 00:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "pity_counts_free_001"
down_revision = "x1_draw_links_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("gacha_sets") as b:
        b.add_column(sa.Column("pity_counts_free", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("gacha_sets") as b:
        b.drop_column("pity_counts_free")
