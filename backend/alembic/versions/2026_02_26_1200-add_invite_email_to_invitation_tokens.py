"""Add invite_email to invitation_tokens

Revision ID: a1b2c3d4e5f6
Revises: 19b3d4d60354
Create Date: 2026-02-26 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'd4e5f6g7h8i9'
down_revision: Union[str, None] = '19b3d4d60354'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('invitation_tokens', sa.Column('invite_email', sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column('invitation_tokens', 'invite_email')
