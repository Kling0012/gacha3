"""targets.discord_webhook_url を外す（Webhook の送り先 #105 をやめて Bot だけにした、利用者 2026-11-21 16:00）

本番にはまだ入っていない列（add_target_discord_001）。戻すと列だけ戻り、値は空になる。

Revision ID: drop_target_webhook_001
Revises: add_discord_bot_001
Create Date: 2026-11-21 06:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "drop_target_webhook_001"
down_revision = "add_discord_bot_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("targets") as b:
        b.drop_column("discord_webhook_url")


def downgrade() -> None:
    op.add_column("targets", sa.Column("discord_webhook_url", sa.String(512), nullable=True))
