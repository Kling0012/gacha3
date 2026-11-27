"""projects.pinned・projects.last_used_at: イベントが多いときの一覧（#352）。

足すだけ。既存の行は pinned=false・last_used_at=NULL（引数なしの一覧は今と同じ）。
一覧を持ち主ごとに引くので created_by に索引を足す。down は索引と列を消すだけ。

Revision ID: projects_pin_used_001
Revises: users_ui_tour_001
Create Date: 2026-11-27 16:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "projects_pin_used_001"
down_revision = "users_ui_tour_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("projects", sa.Column("pinned", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("projects", sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_projects_created_by", "projects", ["created_by"])


def downgrade() -> None:
    op.drop_index("ix_projects_created_by", table_name="projects")
    op.drop_column("projects", "last_used_at")
    op.drop_column("projects", "pinned")
