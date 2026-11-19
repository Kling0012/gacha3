"""Add viewer receive links

Revision ID: add_viewer_receive_links_001
Revises: add_gacha_draws_001, add_gacha_point_settings_001, add_receive_last_opened_at_001
Create Date: 2026-11-19 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "add_viewer_receive_links_001"
down_revision: Union[str, Sequence[str], None] = (
    "add_gacha_draws_001",
    "add_gacha_point_settings_001",
    "add_receive_last_opened_at_001",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "viewer_receive_links",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["target_id"], ["targets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("target_id", "user_id", name="uq_viewer_receive_links_target_user"),
    )
    op.create_index(op.f("ix_viewer_receive_links_id"), "viewer_receive_links", ["id"], unique=False)
    op.create_index(op.f("ix_viewer_receive_links_user_id"), "viewer_receive_links", ["user_id"], unique=False)
    op.create_index(op.f("ix_viewer_receive_links_target_id"), "viewer_receive_links", ["target_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_viewer_receive_links_target_id"), table_name="viewer_receive_links")
    op.drop_index(op.f("ix_viewer_receive_links_user_id"), table_name="viewer_receive_links")
    op.drop_index(op.f("ix_viewer_receive_links_id"), table_name="viewer_receive_links")
    op.drop_table("viewer_receive_links")
