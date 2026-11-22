"""履歴から直す（A-1、2026-11-22）: 取り消しの印と操作の記録。

足すだけ:
- gacha_draws.voided_at・voided_by（空＝今まで通り有効）
- gacha_rolls.voided_at（空＝今まで通り有効。直した古い 1 連 1 行に印を付けて残す）
- gacha_draw_logs（誰がいつ何をしたか）

Revision ID: draw_edits_001
Revises: file_item_kind_001
Create Date: 2026-11-22 23:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "draw_edits_001"
down_revision = "file_item_kind_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("gacha_draws", sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("gacha_draws", sa.Column("voided_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("gacha_rolls", sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "gacha_draw_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("draw_id", sa.Integer(), sa.ForeignKey("gacha_draws.id"), nullable=True),
        sa.Column("roll_id", sa.Integer(), sa.ForeignKey("gacha_rolls.id"), nullable=True),
        sa.Column("target_id", sa.Integer(), sa.ForeignKey("targets.id"), nullable=True),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_gacha_draw_logs_project_id", "gacha_draw_logs", ["project_id"])
    op.create_index("ix_gacha_draw_logs_draw_id", "gacha_draw_logs", ["draw_id"])


def downgrade() -> None:
    op.drop_index("ix_gacha_draw_logs_draw_id", table_name="gacha_draw_logs")
    op.drop_index("ix_gacha_draw_logs_project_id", table_name="gacha_draw_logs")
    op.drop_table("gacha_draw_logs")
    # 印の無い前の版では「取り消した物」を表せないので、数えない物は数えない形にしてから列を消す:
    # 取り消した（直した）古い 1 連 1 行は消す（直した後の中身は新しい形の行にある）、取り消した引きの個数の行は消す
    op.execute("DELETE FROM gacha_rolls WHERE voided_at IS NOT NULL")
    op.execute("DELETE FROM gacha_draw_items WHERE draw_id IN (SELECT id FROM gacha_draws WHERE voided_at IS NOT NULL)")
    op.drop_column("gacha_rolls", "voided_at")
    op.drop_column("gacha_draws", "voided_by")
    op.drop_column("gacha_draws", "voided_at")
