"""merge heads: add_viewer_receive_links_001 + add_gacha_pity_grants_001

PR #88 系（受け取りリンク）と #24/#28 系（天井の付与）が並行してマージされ、
head が 2 本に割れて `alembic upgrade head` が失敗していた。中身は変えずにつなぐだけ。

Revision ID: merge_receive_pity_001
Revises: add_viewer_receive_links_001, add_gacha_pity_grants_001
Create Date: 2026-11-20 01:00:00
"""

revision = "merge_receive_pity_001"
down_revision = ("add_viewer_receive_links_001", "add_gacha_pity_grants_001")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
