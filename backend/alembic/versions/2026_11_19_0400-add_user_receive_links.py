"""Add user receive links

Revision ID: add_user_receive_links_001
Revises: add_deferred_pity_grants_001
Create Date: 2026-11-19 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "add_user_receive_links_001"
down_revision: Union[str, Sequence[str], None] = "add_deferred_pity_grants_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    id_column = sa.Column("id", sa.Integer(), nullable=False)
    user_id_column = sa.Column("user_id", sa.Integer(), nullable=False)
    target_id_column = sa.Column("target_id", sa.Integer(), nullable=False)
    staging_table = sa.Table(
        "user_receive_links",
        sa.MetaData(),
        sa.Column("target_id", sa.Integer(), nullable=False),
    )
    unique_target_claim = sa.UniqueConstraint(
        staging_table.c.target_id,
        name="uq_user_receive_links_target_id",
    )
    op.create_table(
        "user_receive_links",
        id_column,
        user_id_column,
        target_id_column,
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        unique_target_claim,
    )


def downgrade() -> None:
    op.drop_table("user_receive_links")
