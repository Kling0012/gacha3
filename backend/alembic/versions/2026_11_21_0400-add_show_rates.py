"""gacha_sets.show_rates（受け取りページに排出率を出すか、#109）

既存のガチャは出さない（false）。

Revision ID: add_show_rates_001
Revises: add_local_link_001
Create Date: 2026-11-21 04:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "add_show_rates_001"
down_revision = "add_local_link_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("gacha_sets", sa.Column("show_rates", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("gacha_sets", "show_rates")
