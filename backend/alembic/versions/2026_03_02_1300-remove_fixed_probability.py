"""remove fixed_probability from gacha_prizes

Revision ID: remove_fixed_probability_001
Revises: add_probability_001
Create Date: 2026-03-02 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'remove_fixed_probability_001'
down_revision: Union[str, None] = 'add_probability_001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column('gacha_prizes', 'fixed_probability')


def downgrade() -> None:
    op.add_column('gacha_prizes', sa.Column('fixed_probability', sa.Numeric(5, 2), nullable=True))
