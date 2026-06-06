"""add_storage_quota_and_expiry_to_users

Revision ID: a1b2c3d4e5f6
Revises: 0876a083508c
Create Date: 2026-02-24 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '0876a083508c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # storage_quota_bytes: ユーザーのアップロード容量上限（NULL = 無制限）
    op.add_column('users', sa.Column('storage_quota_bytes', sa.BigInteger(), nullable=True))
    # file_expiry_days: アップロードしたファイルが無効化されるまでの日数（NULL = 無期限）
    op.add_column('users', sa.Column('file_expiry_days', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'file_expiry_days')
    op.drop_column('users', 'storage_quota_bytes')
