"""add probability system

Revision ID: add_probability_001
Revises: add_common_files_001
Create Date: 2026-03-02 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'add_probability_001'
down_revision: Union[str, None] = 'add_common_files_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add probability_mode to gacha_sets (weight / fixed)
    op.add_column('gacha_sets', sa.Column(
        'probability_mode',
        sa.String(20),
        nullable=False,
        server_default='weight'
    ))

    # Add fixed_probability to gacha_prizes (個別固定確率 %)
    op.add_column('gacha_prizes', sa.Column(
        'fixed_probability',
        sa.Numeric(5, 2),
        nullable=True
    ))

    # Add probability to prize_tags (タグ確率 %)
    op.add_column('prize_tags', sa.Column(
        'probability',
        sa.Numeric(5, 2),
        nullable=True
    ))


def downgrade() -> None:
    op.drop_column('prize_tags', 'probability')
    op.drop_column('gacha_prizes', 'fixed_probability')
    op.drop_column('gacha_sets', 'probability_mode')
