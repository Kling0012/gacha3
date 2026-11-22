"""メンバーごとの pt の記録（2026-11-22 利用者「PT 登録は一応メンバーごとに。日付 時間 PT 数 メモ」）。

足すだけ: listener_pt_entries を作る。引いた記録（gacha_rolls）には触らない。

Revision ID: listener_pt_entries_001
Revises: discord_visible_cats_001
Create Date: 2026-11-22 12:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "listener_pt_entries_001"
down_revision = "discord_visible_cats_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "listener_pt_entries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("listener_id", sa.Integer(), sa.ForeignKey("listeners.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("pt", sa.Integer(), nullable=False),
        sa.Column("memo", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_listener_pt_entries_id", "listener_pt_entries", ["id"])
    op.create_index("ix_listener_pt_entries_listener_id", "listener_pt_entries", ["listener_id"])
    op.create_index("ix_listener_pt_entries_owner_id", "listener_pt_entries", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_listener_pt_entries_owner_id", table_name="listener_pt_entries")
    op.drop_index("ix_listener_pt_entries_listener_id", table_name="listener_pt_entries")
    op.drop_index("ix_listener_pt_entries_id", table_name="listener_pt_entries")
    op.drop_table("listener_pt_entries")
