"""ウォッチパーティー（2026-11-22 C-9）。

足すだけ: projects.watch_code（共有 URL の code、null = まだ作っていない）・watch_on（偽 = 流さない＝今まで通り）。

Revision ID: project_watch_001
Revises: file_item_kind_001
Create Date: 2026-11-22 23:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "project_watch_001"
down_revision = "file_item_kind_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("watch_code", sa.String(32), nullable=True))
    op.add_column("projects", sa.Column("watch_on", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_projects_watch_code", "projects", ["watch_code"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_projects_watch_code", table_name="projects")
    op.drop_column("projects", "watch_on")
    op.drop_column("projects", "watch_code")
