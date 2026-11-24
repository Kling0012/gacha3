"""users.terms_agreed_at: 利用規約・プライバシーポリシーに同意した時刻（登録の時）。

足すだけ。既存の行は NULL のまま（記録なし）。down は列を消すだけ。

Revision ID: terms_agreed_at_001
Revises: paid_foundation_001
Create Date: 2026-11-24 18:30:00
"""
import sqlalchemy as sa
from alembic import op

revision = "terms_agreed_at_001"
down_revision = "paid_foundation_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("terms_agreed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "terms_agreed_at")
