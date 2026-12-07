"""prize_file_overrides: メンバーごとのファイル（#383）。景品×メンバーで 1 行、その人が受け取るファイルを差し替える。

足すだけ（景品・メンバー・ファイルを消すと一緒に消える）。行が無ければ今まで通り景品のファイル。down は表を消すだけ。

Revision ID: s2_prize_override_001
Revises: s2_prize_flags_001
Create Date: 2026-12-08 01:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "s2_prize_override_001"
down_revision = "s2_prize_flags_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "prize_file_overrides",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("gacha_prize_id", sa.Integer(), sa.ForeignKey("gacha_prizes.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("target_id", sa.Integer(), sa.ForeignKey("targets.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("file_id", sa.Integer(), sa.ForeignKey("files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("gacha_prize_id", "target_id", name="uq_prize_file_overrides_prize_target"),
    )


def downgrade() -> None:
    op.drop_table("prize_file_overrides")
