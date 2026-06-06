"""add_text_content_to_files

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-02-24 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # file_type: 'file' or 'text' (テキスト/リンク入力)
    op.add_column('files', sa.Column('file_type', sa.String(length=10), nullable=False, server_default='file'))
    # text_content: テキストエントリーの内容（他サービスのDLリンクなど）
    op.add_column('files', sa.Column('text_content', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('files', 'text_content')
    op.drop_column('files', 'file_type')
