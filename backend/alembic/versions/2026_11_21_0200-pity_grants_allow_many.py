"""gacha_pity_grants の一意の制約を外す（交換の天井は同じリスナーに何件も出来る）

行は消さない・変えない。

Revision ID: pity_grants_many_001
Revises: add_target_discord_001
Create Date: 2026-11-21 02:00:00
"""
from alembic import op

revision = "pity_grants_many_001"
down_revision = "add_target_discord_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("uq_gacha_pity_grants_target_prize", "gacha_pity_grants", type_="unique")


def downgrade() -> None:
    # 戻すときは重複を 1 件に寄せてから付け直す（pending の古い方を残す）
    op.execute(
        "DELETE FROM gacha_pity_grants a USING gacha_pity_grants b "
        "WHERE a.gacha_set_id = b.gacha_set_id AND a.target_id = b.target_id "
        "AND a.gacha_prize_id = b.gacha_prize_id AND a.id > b.id"
    )
    op.create_unique_constraint(
        "uq_gacha_pity_grants_target_prize", "gacha_pity_grants", ["gacha_set_id", "target_id", "gacha_prize_id"]
    )
