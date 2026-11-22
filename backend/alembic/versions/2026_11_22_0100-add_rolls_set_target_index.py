"""gacha_rolls に (gacha_set_id, target_id) の複合索引を足す（#167、2026-11-22 軽量化）。

回すたびの「その人のそのガチャ」の数え・持っている景品・履歴が、1 人に何万行あっても索引で引けるように。
索引を足すだけで、行は 1 つも変えない。down で索引を消す。

Revision ID: add_rolls_set_target_idx_001
Revises: add_listeners_001
Create Date: 2026-11-22 01:00:00
"""
from alembic import op

revision = "add_rolls_set_target_idx_001"
down_revision = "add_listeners_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_gacha_rolls_set_target", "gacha_rolls", ["gacha_set_id", "target_id"])


def downgrade() -> None:
    op.drop_index("ix_gacha_rolls_set_target", table_name="gacha_rolls")
