"""サイトの秘密の設定 site_secrets を足す（2026-11-22 利用者「トークンはサイト管理から入れられるように」）。

足すだけ。ほかの表・列は変えない。行が無ければ今まで通り環境変数の値を使う。
down で表を消す（環境変数の値に戻る）。

Revision ID: add_site_secrets_001
Revises: add_short_code_001
Create Date: 2026-11-22 09:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "add_site_secrets_001"
down_revision = "add_short_code_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "site_secrets",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("value_enc", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("site_secrets")
