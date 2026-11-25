"""subscriptions.cancel_at: ポータルの解約予約時刻を保持する。

足すだけ。既存の行は NULL のまま（記録なし）。down は列を消すだけ。

Revision ID: subscription_cancel_at_001
Revises: terms_agreed_at_001
Create Date: 2026-11-25 00:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "subscription_cancel_at_001"
down_revision = "terms_agreed_at_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "subscriptions",
        sa.Column("cancel_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("subscriptions", "cancel_at")
