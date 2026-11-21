"""add targets.discord_webhook_url（リスナーごとの Discord の送り先）

既存の行は null（送らない）。

Revision ID: add_target_discord_001
Revises: add_gacha_bundles_001
Create Date: 2026-11-21 01:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "add_target_discord_001"
down_revision = "add_gacha_bundles_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("targets", sa.Column("discord_webhook_url", sa.String(512), nullable=True))


def downgrade() -> None:
    op.drop_column("targets", "discord_webhook_url")
