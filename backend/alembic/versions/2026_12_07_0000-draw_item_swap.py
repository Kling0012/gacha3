"""gacha_draw_items.is_swap: 確定枠（per_draw）で中身を置き換えた有料の行の印（#124-5）。

足すだけ。既存の行は false（置き換えた行か区別できないので、今までどおり天井の累計に数えない）。down は列を消すだけ。

Revision ID: draw_item_swap_001
Revises: gacha_order_solo_001
Create Date: 2026-12-07 00:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "draw_item_swap_001"
down_revision = "gacha_order_solo_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("gacha_draw_items", sa.Column("is_swap", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("gacha_draw_items", "is_swap")
