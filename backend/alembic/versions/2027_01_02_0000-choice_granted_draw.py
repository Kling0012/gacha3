"""gacha_pity_grants に granted_draw_id（選んだ景品を渡した引き）を足す（#573）。

その引きを取り消した時に、交換の権利を交換待ちに戻すための印。足すだけ。既存の行は NULL（今まで通り）。
外部キーにはしない（draw_id と同じく、引きを消す経路が多いため）。down は列と索引を消すだけ。

Revision ID: choice_granted_draw_001
Revises: pity_counts_free_001
Create Date: 2027-01-02 00:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "choice_granted_draw_001"
down_revision = "pity_counts_free_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("gacha_pity_grants") as b:
        b.add_column(sa.Column("granted_draw_id", sa.Integer(), nullable=True))
        b.create_index("ix_gacha_pity_grants_granted_draw_id", ["granted_draw_id"])


def downgrade() -> None:
    with op.batch_alter_table("gacha_pity_grants") as b:
        b.drop_index("ix_gacha_pity_grants_granted_draw_id")
        b.drop_column("granted_draw_id")
