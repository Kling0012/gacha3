"""リアグの発注原価と pt の円換算（2026-11-22 B-6）。

足すだけ: files.cost_yen（1 個あたりの円、null = 入れていない）、users.pt_yen_rate（1pt の円、null = 利益率を出さない）。
既存の行は書き換えない。

Revision ID: file_cost_001
Revises: project_watch_001
Create Date: 2026-11-22 23:30:00
"""
import sqlalchemy as sa
from alembic import op

revision = "file_cost_001"
down_revision = "project_watch_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("files", sa.Column("cost_yen", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("pt_yen_rate", sa.Numeric(10, 4), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "pt_yen_rate")
    op.drop_column("files", "cost_yen")
