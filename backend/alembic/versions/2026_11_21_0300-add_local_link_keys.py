"""端末で引いた結果から受け取りリンクを出す（#107）: projects.local_key・gacha_draws.local_id

既存の行は null（今までどおり）。

Revision ID: add_local_link_001
Revises: pity_grants_many_001
Create Date: 2026-11-21 03:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "add_local_link_001"
down_revision = "pity_grants_many_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("local_key", sa.String(64), nullable=True))
    op.create_index("ix_projects_local_key", "projects", ["local_key"])
    op.add_column("gacha_draws", sa.Column("local_id", sa.String(64), nullable=True))
    op.create_index("ix_gacha_draws_local_id", "gacha_draws", ["local_id"])


def downgrade() -> None:
    op.drop_index("ix_gacha_draws_local_id", table_name="gacha_draws")
    op.drop_column("gacha_draws", "local_id")
    op.drop_index("ix_projects_local_key", table_name="projects")
    op.drop_column("projects", "local_key")
