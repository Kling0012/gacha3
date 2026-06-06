"""merge password reset and file stock heads

Revision ID: merge_stock_pwd_001
Revises: add_password_reset_tokens_001, add_file_stock_quantity_001
Create Date: 2026-03-21 13:00:00.000000

"""
from typing import Sequence, Union


# revision identifiers, used by Alembic.
revision: str = "merge_stock_pwd_001"
down_revision: Union[str, Sequence[str], None] = (
    "add_password_reset_tokens_001",
    "add_file_stock_quantity_001",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
