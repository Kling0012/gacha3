"""add viewer receive links

Revision ID: add_viewer_receive_links_001
Revises: add_gacha_pity_rules_001, add_comp_to_gacha_rolls_001, add_gacha_draw_kind_001
Create Date: 2026-11-19 06:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "add_viewer_receive_links_001"
down_revision: Union[str, Sequence[str], None] = (
    "add_gacha_pity_rules_001",
    "add_comp_to_gacha_rolls_001",
    "add_gacha_draw_kind_001",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "viewer_receive_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "target_id",
            sa.Integer(),
            sa.ForeignKey("targets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("dl_token", sa.String(length=64), nullable=False),
        sa.Column(
            "added_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "user_id",
            "target_id",
            name="uq_viewer_receive_links_user_target",
        ),
    )
    op.create_index("ix_viewer_receive_links_user_id", "viewer_receive_links", ["user_id"])
    op.create_index("ix_viewer_receive_links_target_id", "viewer_receive_links", ["target_id"])
    op.create_index("ix_viewer_receive_links_dl_token", "viewer_receive_links", ["dl_token"])


def downgrade() -> None:
    op.drop_index("ix_viewer_receive_links_dl_token", table_name="viewer_receive_links")
    op.drop_index("ix_viewer_receive_links_target_id", table_name="viewer_receive_links")
    op.drop_index("ix_viewer_receive_links_user_id", table_name="viewer_receive_links")
    op.drop_table("viewer_receive_links")
