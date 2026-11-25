"""duplicate_subscriptions: 2 つ目の有効サブスクの記録と通知状態。

足すだけ。既存データは移行しない。down は表を消すだけ。

Revision ID: duplicate_subscriptions_001
Revises: terms_agreed_at_001
Create Date: 2026-11-24 19:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "duplicate_subscriptions_001"
down_revision = "terms_agreed_at_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "duplicate_subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.String(100), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("customer_id", sa.String(100), nullable=False),
        sa.Column("extra_subscription_id", sa.String(100), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.Column("notification_status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["billing_events.event_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("event_id", name="uq_duplicate_subscriptions_event_id"),
    )
    op.create_index("ix_duplicate_subscriptions_user_id", "duplicate_subscriptions", ["user_id"])
    op.create_index("ix_duplicate_subscriptions_customer_id", "duplicate_subscriptions", ["customer_id"])
    op.create_index("ix_duplicate_subscriptions_extra_subscription_id", "duplicate_subscriptions", ["extra_subscription_id"])


def downgrade() -> None:
    op.drop_table("duplicate_subscriptions")
