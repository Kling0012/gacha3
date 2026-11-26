"""課金の冪等用に checkout_intents・duplicate_subscriptions を足す。

Revision ID: billing_idempotency_001
Revises: subscription_cancel_at_001
Create Date: 2026-11-26 00:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "billing_idempotency_001"
down_revision = "subscription_cancel_at_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "checkout_intents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tier", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(100), nullable=False),
        sa.Column("session_id", sa.String(100), nullable=True),
        sa.Column("url", sa.String(1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "tier", name="uq_checkout_intents_user_tier"),
    )
    op.create_table(
        "duplicate_subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.String(100), nullable=False, unique=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("subscription_id", sa.String(100), nullable=False, unique=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_duplicate_subscriptions_user_id", "duplicate_subscriptions", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_duplicate_subscriptions_user_id", table_name="duplicate_subscriptions")
    op.drop_table("duplicate_subscriptions")
    op.drop_table("checkout_intents")
