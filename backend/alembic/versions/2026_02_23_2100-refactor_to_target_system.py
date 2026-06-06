"""refactor to target system

Revision ID: refactor_target_001
Revises: e4a2ea7e2a65
Create Date: 2026-02-23 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'refactor_target_001'
down_revision: Union[str, None] = 'e4a2ea7e2a65'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create targets table
    op.create_table(
        'targets',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('project_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('dl_token', sa.String(length=64), nullable=False),
        sa.Column('is_archived', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('archived_name', sa.String(length=255), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), onupdate=sa.func.now()),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_targets_id', 'targets', ['id'])
    op.create_index('ix_targets_project_id', 'targets', ['project_id'])
    op.create_unique_constraint('uq_targets_dl_token', 'targets', ['dl_token'])

    # 2. Add new columns to gacha_sets
    op.add_column('gacha_sets', sa.Column('draw_mode', sa.String(length=20), nullable=False, server_default='repeatable'))
    op.add_column('gacha_sets', sa.Column('source_set_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_gacha_sets_source_set', 'gacha_sets', 'gacha_sets', ['source_set_id'], ['id'])

    # 3. Modify gacha_rolls: user_id -> target_id
    op.add_column('gacha_rolls', sa.Column('target_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_gacha_rolls_target', 'gacha_rolls', 'targets', ['target_id'], ['id'], ondelete='CASCADE')
    op.create_index('ix_gacha_rolls_target_id', 'gacha_rolls', ['target_id'])
    # Drop old user_id column and foreign key
    op.drop_constraint('gacha_rolls_user_id_fkey', 'gacha_rolls', type_='foreignkey')
    op.drop_index('ix_gacha_rolls_user_id', 'gacha_rolls')
    op.drop_column('gacha_rolls', 'user_id')

    # 4. Modify distributions: user_id -> target_id, remove gacha_set_id and download_token
    op.add_column('distributions', sa.Column('target_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_distributions_target', 'distributions', 'targets', ['target_id'], ['id'], ondelete='CASCADE')
    # Drop old columns
    op.drop_constraint('distributions_user_id_fkey', 'distributions', type_='foreignkey')
    op.drop_column('distributions', 'user_id')
    op.drop_column('distributions', 'gacha_set_id')
    op.drop_column('distributions', 'download_token')

    # 5. Remove site_role from users
    op.drop_column('users', 'site_role')

    # 6. Drop project_members table
    op.drop_table('project_members')


def downgrade() -> None:
    # This is a major refactor, downgrade is not supported
    # If needed, restore from backup
    pass
