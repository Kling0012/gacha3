"""deferred_pity_grants に granted_draw_id（持ち越しを渡した引き）を足す（#604）。

その引きを取り消した時に、持ち越しを「まだ渡していない」に戻すための印。足すだけ。既存の行は NULL（今まで通り）。
外部キーにはしない（draw_id と同じく、引きを消す経路が多いため）。down は列と索引を消すだけ。

Revision ID: deferred_granted_draw_001
Revises: choice_granted_draw_001
Create Date: 2027-01-02 01:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "deferred_granted_draw_001"
down_revision = "choice_granted_draw_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("deferred_pity_grants") as b:
        b.add_column(sa.Column("granted_draw_id", sa.Integer(), nullable=True))
        b.create_index("ix_deferred_pity_grants_granted_draw_id", ["granted_draw_id"])


def downgrade() -> None:
    with op.batch_alter_table("deferred_pity_grants") as b:
        b.drop_index("ix_deferred_pity_grants_granted_draw_id")
        b.drop_column("granted_draw_id")
