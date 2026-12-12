"""users.token_version: ログインの状態の版（#426）。

パスワードの再設定・サイト管理からの変更・パスワードを止めた時に上げ、前の access/refresh token を
使えなくするために access/refresh token に入れる値。既存の行は 0（最初の版）。down は列を消すだけ。

Revision ID: users_token_version_001
Revises: x1_draw_links_001
Create Date: 2026-12-12 11:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "users_token_version_001"
down_revision = "x1_draw_links_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    column = sa.Column("token_version", sa.Integer(), nullable=False, server_default=sa.text("0"))
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("users") as b:
            b.add_column(column)
    else:
        op.add_column("users", column)


def downgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.drop_column("token_version")
