"""音声・動画景品の文字起こしと WebVTT 字幕カラムを files に追加する。

既存の行はすべて NULL のまま有効（後方互換）。

Revision ID: file_captions_transcripts_001
Revises: deferred_granted_draw_001
Create Date: 2026-12-23 00:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "file_captions_transcripts_001"
down_revision = "deferred_granted_draw_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("files") as b:
        b.add_column(sa.Column("transcript", sa.Text(), nullable=True))
        b.add_column(sa.Column("caption_path", sa.String(length=500), nullable=True))
        b.add_column(sa.Column("caption_lang", sa.String(length=16), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("files") as b:
        b.drop_column("caption_lang")
        b.drop_column("caption_path")
        b.drop_column("transcript")
