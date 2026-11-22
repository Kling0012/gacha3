"""pt の残高（A-3、利用者 2026-11-22 21:36）: 回した分の消費がどの引きの物かを持つ。

足すだけ: listener_pt_entries.draw_id（gacha_draws.id）。今ある記録は NULL のまま（手で登録した物）。
その引きを取り消す（voided_at）と、その消費は残高に数えない。

Revision ID: pt_entry_draw_001
Revises: prize_placeholder_001
Create Date: 2026-11-22 23:40:00
"""
import sqlalchemy as sa
from alembic import op

revision = "pt_entry_draw_001"
down_revision = "prize_placeholder_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("listener_pt_entries", sa.Column("draw_id", sa.Integer(), sa.ForeignKey("gacha_draws.id", ondelete="SET NULL"), nullable=True))
    op.create_index("ix_listener_pt_entries_draw_id", "listener_pt_entries", ["draw_id"])


def downgrade() -> None:
    op.drop_index("ix_listener_pt_entries_draw_id", table_name="listener_pt_entries")
    op.drop_column("listener_pt_entries", "draw_id")
