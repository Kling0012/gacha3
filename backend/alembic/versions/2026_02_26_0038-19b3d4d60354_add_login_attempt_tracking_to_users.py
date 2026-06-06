"""Add login attempt tracking to users

Revision ID: 19b3d4d60354
Revises: c3d4e5f6g7h8
Create Date: 2026-02-26 00:38:19.564946

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '19b3d4d60354'
down_revision: Union[str, None] = 'c3d4e5f6g7h8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add columns with default values for existing rows
    op.add_column('users', sa.Column('failed_login_attempts', sa.Integer(), nullable=True))
    op.add_column('users', sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True))

    # Set default values for existing rows
    op.execute("UPDATE users SET failed_login_attempts = 0 WHERE failed_login_attempts IS NULL")

    # Now make failed_login_attempts NOT NULL
    op.alter_column('users', 'failed_login_attempts',
                   existing_type=sa.Integer(),
                   nullable=False)


def downgrade() -> None:
    op.drop_column('users', 'locked_until')
    op.drop_column('users', 'failed_login_attempts')
