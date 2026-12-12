"""draw_id を配ポスの使用・選べる天井の権利・あとで渡す天井に足す（#445）。

引きを取り消した時に、その引きが作った行を外す・戻すための印。足すだけ。既存の行は NULL（今まで通り）。
外部キーにはしない（引きを消す経路が多いため）。down は列と索引を消すだけ。

Revision ID: x1_draw_links_001
Revises: w2_prize_order_001
Create Date: 2026-12-12 10:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "x1_draw_links_001"
down_revision = "w2_prize_order_001"
branch_labels = None
depends_on = None

TABLES = ("distribution_bonus_uses", "gacha_pity_grants", "deferred_pity_grants")


def upgrade() -> None:
    for t in TABLES:
        with op.batch_alter_table(t) as b:
            b.add_column(sa.Column("draw_id", sa.Integer(), nullable=True))
            b.create_index(f"ix_{t}_draw_id", ["draw_id"])


def downgrade() -> None:
    for t in TABLES:
        with op.batch_alter_table(t) as b:
            b.drop_index(f"ix_{t}_draw_id")
            b.drop_column("draw_id")
