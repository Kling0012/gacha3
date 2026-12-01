"""gacha_sets.sort_order and projects.is_solo for gacha import.

Existing gacha sets keep their created order. Import uses the last order and
draft status. down drops only the two added columns.

Revision ID: gacha_order_import_001
Revises: projects_pin_used_001
Create Date: 2026-12-01 00:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "gacha_order_import_001"
down_revision = "projects_pin_used_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column("is_solo", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "gacha_sets",
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.execute(
        """
        UPDATE gacha_sets AS target
        SET sort_order = ranked.order_number
        FROM (
            SELECT id, ROW_NUMBER() OVER (
                PARTITION BY project_id
                ORDER BY created_at ASC NULLS LAST, id ASC
            ) AS order_number
            FROM gacha_sets
        ) AS ranked
        WHERE target.id = ranked.id
        """
    )


def downgrade() -> None:
    op.drop_column("gacha_sets", "sort_order")
    op.drop_column("projects", "is_solo")
