"""add stock_quantity to files

Revision ID: add_file_stock_quantity_001
Revises: remove_fixed_probability_001
Create Date: 2026-03-21 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "add_file_stock_quantity_001"
down_revision: Union[str, None] = "remove_fixed_probability_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("files", sa.Column("stock_quantity", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "ck_files_stock_quantity_non_negative",
        "files",
        "stock_quantity >= 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_files_stock_quantity_non_negative", "files", type_="check")
    op.drop_column("files", "stock_quantity")
