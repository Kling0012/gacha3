"""add failed_attempts to password_reset_tokens

Revision ID: add_reset_attempts_001
Revises: merge_stock_pwd_001
Create Date: 2026-08-26 17:30:00

6-digit reset codes live in a brute-forceable space (10^6); this column
counts failed code verifications per token so the endpoint can void a
token after 5 wrong attempts.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "add_reset_attempts_001"
down_revision: Union[str, Sequence[str], None] = "merge_stock_pwd_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "password_reset_tokens",
        sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("password_reset_tokens", "failed_attempts")
