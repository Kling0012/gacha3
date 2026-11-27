"""users.ui_tour: 画面の上の案内（初回ガイド）の進み具合（#350）。

足すだけ。既存の行は NULL のまま（API は申し出なしの既定値で返す）。down は列を消すだけ。

Revision ID: users_ui_tour_001
Revises: prize_tags_per_set_001
Create Date: 2026-11-27 15:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "users_ui_tour_001"
down_revision = "prize_tags_per_set_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("ui_tour", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "ui_tour")
