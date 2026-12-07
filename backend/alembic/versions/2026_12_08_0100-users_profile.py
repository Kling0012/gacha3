"""users に受け取りページの配信者欄の列を足す（#390）。

足すだけ。既存の行は空のまま（次の配信を出すは false）。down は足した列を消すだけ。

Revision ID: s3_profile_001
Revises: s2_discord_msg_001
Create Date: 2026-12-08 01:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "s3_profile_001"
down_revision = "s2_discord_msg_001"
branch_labels = None
depends_on = None


def _columns():
    fk = sa.ForeignKey("files.id", ondelete="SET NULL", name="fk_users_profile_icon_file_id")
    return [
        sa.Column("profile_handle", sa.String(50), nullable=True),
        sa.Column("profile_icon_file_id", sa.Integer(), fk, nullable=True),
        sa.Column("profile_bio", sa.String(160), nullable=True),
        sa.Column("profile_links", sa.JSON(), nullable=True),
        sa.Column("profile_show_next", sa.Boolean(), nullable=False, server_default=sa.false()),
    ]


def upgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("users") as b:
            for c in _columns():
                b.add_column(c)
    else:
        for c in _columns():
            op.add_column("users", c)


def downgrade() -> None:
    # 外部キーは列と一緒に消える
    with op.batch_alter_table("users") as b:
        for c in reversed(_columns()):
            b.drop_column(c.name)
