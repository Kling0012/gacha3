"""gacha_sets.sort_order・projects.is_solo: イベントの中のガチャの並びと、単体のガチャの置き場（#356・#346 案 A）。

足すだけ。既存のガチャはイベントごとに作った順（id 順）で 0, 1, 2… を入れる（今の一覧と同じ並び）。
既存のイベントは is_solo=false（見え方は変わらない）。down は 2 列を消すだけ。

Revision ID: gacha_order_solo_001
Revises: projects_pin_used_001
Create Date: 2026-12-04 00:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "gacha_order_solo_001"
down_revision = "projects_pin_used_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("gacha_sets", sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"))
    # 同じイベントで id が小さいガチャの数 = 作った順の番号（PostgreSQL・SQLite の両方で動く形）
    op.execute(
        "UPDATE gacha_sets SET sort_order = (SELECT COUNT(*) FROM gacha_sets AS g2 "
        "WHERE g2.project_id = gacha_sets.project_id AND g2.id < gacha_sets.id)"
    )
    op.add_column("projects", sa.Column("is_solo", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("projects", "is_solo")
    op.drop_column("gacha_sets", "sort_order")
