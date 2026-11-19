"""Add receive_last_opened_at to targets

Revision ID: add_receive_last_opened_at_001
<<<<<<< HEAD
Revises: add_deferred_pity_grants_001
=======
Revises: add_gacha_bundle_price_001
>>>>>>> master
Create Date: 2026-11-18 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "add_receive_last_opened_at_001"
<<<<<<< HEAD
down_revision: Union[str, Sequence[str], None] = "add_deferred_pity_grants_001"
=======
down_revision: Union[str, Sequence[str], None] = "add_gacha_bundle_price_001"
>>>>>>> master
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "targets",
        sa.Column("receive_last_opened_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("targets", "receive_last_opened_at")
