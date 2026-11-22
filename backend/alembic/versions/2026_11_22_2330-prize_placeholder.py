"""景品の仮置き（2026-11-22 利用者決定: ファイル無しで当たりの景品を作り、後からファイルを設定する）。

足すだけ: gacha_prizes.is_placeholder（既定 false）。既存の行は書き換えない。
今あるファイル無しの当たり景品（古い作り）は false のまま＝受け取りページの見え方は今まで通り。

Revision ID: prize_placeholder_001
Revises: project_watch_001
Create Date: 2026-11-22 23:30:00
"""
import sqlalchemy as sa
from alembic import op

revision = "prize_placeholder_001"
down_revision = "project_watch_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("gacha_prizes", sa.Column("is_placeholder", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("gacha_prizes", "is_placeholder")
