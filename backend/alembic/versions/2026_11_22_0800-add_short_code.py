"""受け取りリンクの短い別名 short_code を targets・listeners に足す（2026-11-22 利用者決定）。

足すだけ。dl_token・ほかの列は 1 行も変えない。既存の行にも英数字 10 文字の別名を埋める。
別名は targets・listeners をまたいで重ならないように作る（/s/{code} は両方を引く）。
down で列と索引を消す（長いリンクはそのまま開ける）。

Revision ID: add_short_code_001
Revises: files_owner_library_001
Create Date: 2026-11-22 08:00:00
"""
import secrets
import string

import sqlalchemy as sa
from alembic import op

revision = "add_short_code_001"
down_revision = "files_owner_library_001"
branch_labels = None
depends_on = None

_ALPHABET = string.ascii_letters + string.digits  # app.utils.short_code と同じ（migration は app に依存しない）
_LENGTH = 10
_TABLES = ("targets", "listeners")


def _code(used: set) -> str:
    while True:
        c = "".join(secrets.choice(_ALPHABET) for _ in range(_LENGTH))
        if c not in used:
            used.add(c)
            return c


def upgrade() -> None:
    bind = op.get_bind()
    for t in _TABLES:
        op.add_column(t, sa.Column("short_code", sa.String(16), nullable=True))
    used: set = set()
    for t in _TABLES:
        ids = [r[0] for r in bind.execute(sa.text(f"select id from {t} where short_code is null order by id"))]
        rows = [{"i": i, "c": _code(used)} for i in ids]
        if rows:
            bind.execute(sa.text(f"update {t} set short_code = :c where id = :i"), rows)
    for t in _TABLES:
        op.create_index(f"ix_{t}_short_code", t, ["short_code"], unique=True)
        with op.batch_alter_table(t) as b:
            b.alter_column("short_code", existing_type=sa.String(16), nullable=False)


def downgrade() -> None:
    for t in _TABLES:
        op.drop_index(f"ix_{t}_short_code", table_name=t)
        with op.batch_alter_table(t) as b:
            b.drop_column("short_code")
