"""add gacha_sets.bundles (まとめ買い [{pt, rolls}]、最大 5 個)

既存の bundle_count / bundle_price は 1 個目の旧い形として残す（行はそのまま、新しい列は null）。

Revision ID: add_gacha_bundles_001
Revises: merge_receive_pity_001
Create Date: 2026-11-20 02:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "add_gacha_bundles_001"
down_revision = "merge_receive_pity_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("gacha_sets", sa.Column("bundles", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("gacha_sets", "bundles")
