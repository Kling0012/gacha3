"""add_tags_and_pity_system

Revision ID: c3d4e5f6g7h8
Revises: b2c3d4e5f6a7
Create Date: 2026-02-25 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3d4e5f6g7h8'
down_revision: Union[str, None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create prize_tags table
    op.create_table(
        'prize_tags',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('project_id', sa.Integer(), sa.ForeignKey('projects.id'), nullable=False, index=True),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('color', sa.String(length=7), nullable=True),  # hex color e.g. #FF0000
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint('project_id', 'name', name='uix_prize_tags_project_name'),
    )

    # Add tag_id to gacha_prizes
    op.add_column('gacha_prizes', sa.Column('tag_id', sa.Integer(), sa.ForeignKey('prize_tags.id'), nullable=True))

    # Add pity (天井) columns to gacha_sets
    op.add_column('gacha_sets', sa.Column('pity_enabled', sa.Boolean(), nullable=False, server_default='false'))
    op.add_column('gacha_sets', sa.Column('pity_count', sa.Integer(), nullable=True))

    # Add is_pity flag to gacha_rolls (marks rolls triggered by pity)
    op.add_column('gacha_rolls', sa.Column('is_pity', sa.Boolean(), nullable=False, server_default='false'))


def downgrade() -> None:
    op.drop_column('gacha_rolls', 'is_pity')
    op.drop_column('gacha_sets', 'pity_count')
    op.drop_column('gacha_sets', 'pity_enabled')
    op.drop_column('gacha_prizes', 'tag_id')
    op.drop_table('prize_tags')
