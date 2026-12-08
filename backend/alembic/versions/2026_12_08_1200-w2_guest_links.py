"""ログインなしの端末の受け取りリンク（#389）: ゲストの印と端末の目印のハッシュ、リンクの期限と預かった量。

足すだけ。既存の人は is_guest が false・ハッシュが NULL、既存のリンクは期限が NULL・量が 0（今まで通り）。down は列を消すだけ。

Revision ID: w2_guest_links_001
Revises: s3_schedule_001
Create Date: 2026-12-08 12:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "w2_guest_links_001"
down_revision = "s3_schedule_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("is_guest", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("users", sa.Column("guest_key_hash", sa.String(64), nullable=True))
    op.create_index("ix_users_guest_key_hash", "users", ["guest_key_hash"], unique=True)
    op.add_column("targets", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_targets_expires_at", "targets", ["expires_at"])
    op.add_column("targets", sa.Column("guest_bytes", sa.BigInteger(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("targets", "guest_bytes")
    op.drop_index("ix_targets_expires_at", table_name="targets")
    op.drop_column("targets", "expires_at")
    op.drop_index("ix_users_guest_key_hash", table_name="users")
    op.drop_column("users", "guest_key_hash")
    op.drop_column("users", "is_guest")
