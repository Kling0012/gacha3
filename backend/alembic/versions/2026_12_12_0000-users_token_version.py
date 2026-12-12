"""users.token_version: パスワードの再設定・変更・無効化で古いトークンを失効させる（#426）。

足すだけ。既存の行は 0（今のトークンは版を持たないので、0 として通る）。down は列を消すだけ。

Revision ID: users_token_version_001
Revises: w2_prize_order_001
Create Date: 2026-12-12 00:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "users_token_version_001"
down_revision = "w2_prize_order_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.add_column(sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.drop_column("token_version")
