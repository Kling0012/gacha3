"""page_view_daily: ページの表示の数を 1 ページ 1 日 1 行で持つ表（#379）。

足すだけ。誰が見たか（ユーザー ID・IP・UA）は持たない。down は表を消すだけ。

Revision ID: page_view_daily_001
Revises: gacha_order_solo_001
Create Date: 2026-12-07 00:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "page_view_daily_001"
down_revision = "gacha_order_solo_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "page_view_daily",
        sa.Column("page", sa.Text(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("page", "day"),
    )


def downgrade() -> None:
    op.drop_table("page_view_daily")
