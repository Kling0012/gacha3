"""gacha_prizes.sort_order: 景品の表示順（#275）。

足すだけ。既存の行は NULL（今の並び＝重みの大きい順のまま）。抽選の並びには使わない。down は列を消すだけ。

Revision ID: w2_prize_order_001
Revises: w2_guest_links_001
Create Date: 2026-12-08 13:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "w2_prize_order_001"
down_revision = "w2_guest_links_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("gacha_prizes") as b:
        b.add_column(sa.Column("sort_order", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("gacha_prizes") as b:
        b.drop_column("sort_order")
