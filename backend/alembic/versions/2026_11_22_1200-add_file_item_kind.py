"""景品ファイルの種類（2026-11-22 B-7 アイコンリング・壁紙・ヘッダーなどを縦横比から推定）。

足すだけ: files.item_kind（文字列、null = 未設定＝今まで通りの見え方）。既存の行は書き換えない。

Revision ID: file_item_kind_001
Revises: discord_visible_cats_001
Create Date: 2026-11-22 12:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "file_item_kind_001"
down_revision = "discord_visible_cats_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("files", sa.Column("item_kind", sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column("files", "item_kind")
