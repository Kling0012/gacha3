"""1 回の引きを 1 行にまとめる（2026-11-22 利用者 14:37「引いた順番は残す」・20:15「新しい分だけ新しい形」）。

足すだけ:
- gacha_draws に seq（引いた順の配列）・first_roll・roll_count・pt_total（どれも空を許す。空の行は今までどおり gacha_rolls を持つ古い形）
- gacha_draw_items（1 回の引きの景品ごと・印ごとの個数。集計はこの count を足す）

古い記録（gacha_rolls）は 1 行も動かさない。down は新しい表と列を消す（新しい形で引いた分は消える）。

Revision ID: compact_draws_001
Revises: discord_visible_cats_001
Create Date: 2026-11-22 12:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "compact_draws_001"
down_revision = "discord_visible_cats_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("gacha_draws", sa.Column("seq", sa.JSON(), nullable=True))
    op.add_column("gacha_draws", sa.Column("first_roll", sa.Integer(), nullable=True))
    op.add_column("gacha_draws", sa.Column("roll_count", sa.Integer(), nullable=True))
    op.add_column("gacha_draws", sa.Column("pt_total", sa.Integer(), nullable=True))
    op.create_table(
        "gacha_draw_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("draw_id", sa.Integer(), sa.ForeignKey("gacha_draws.id"), nullable=False),
        sa.Column("gacha_set_id", sa.Integer(), sa.ForeignKey("gacha_sets.id"), nullable=False),
        sa.Column("target_id", sa.Integer(), sa.ForeignKey("targets.id"), nullable=False),
        sa.Column("gacha_prize_id", sa.Integer(), sa.ForeignKey("gacha_prizes.id"), nullable=False),
        sa.Column("is_pity", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_free_draw", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_comp", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("pt_spent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_gacha_draw_items_draw_id", "gacha_draw_items", ["draw_id"])
    op.create_index("ix_gacha_draw_items_target_id", "gacha_draw_items", ["target_id"])
    op.create_index("ix_gacha_draw_items_set_target", "gacha_draw_items", ["gacha_set_id", "target_id"])


def downgrade() -> None:
    op.drop_index("ix_gacha_draw_items_set_target", table_name="gacha_draw_items")
    op.drop_index("ix_gacha_draw_items_target_id", table_name="gacha_draw_items")
    op.drop_index("ix_gacha_draw_items_draw_id", table_name="gacha_draw_items")
    op.drop_table("gacha_draw_items")
    # 新しい形の引き（seq あり）は gacha_rolls を持たないので、列を消す前に 1 連 1 行へ広げて残す（失わない）
    bind = op.get_bind()
    draws = bind.execute(sa.text(
        "SELECT id, gacha_set_id, target_id, seq, first_roll, created_at FROM gacha_draws WHERE seq IS NOT NULL ORDER BY id"
    )).fetchall()
    rolls = sa.table(
        "gacha_rolls",
        sa.column("gacha_set_id", sa.Integer), sa.column("target_id", sa.Integer), sa.column("gacha_prize_id", sa.Integer),
        sa.column("roll_number", sa.Integer), sa.column("is_pity", sa.Boolean), sa.column("is_free_draw", sa.Boolean),
        sa.column("is_comp", sa.Boolean), sa.column("pt_spent", sa.Integer), sa.column("draw_id", sa.Integer),
        sa.column("rolled_at", sa.DateTime(timezone=True)),
    )
    import json
    for d in draws:
        seq = d.seq if isinstance(d.seq, dict) else json.loads(d.seq)
        pal, idx = seq.get("p") or [], seq.get("i") or []
        flags, pts = seq.get("f") or {}, seq.get("pt") or {}
        rows = []
        for k, j in enumerate(idx):
            f = int(flags.get(str(k), 0))
            rows.append(dict(
                gacha_set_id=d.gacha_set_id, target_id=d.target_id, gacha_prize_id=pal[j],
                roll_number=(d.first_roll or 1) + k, is_pity=bool(f & 1), is_free_draw=bool(f & 2), is_comp=bool(f & 4),
                pt_spent=int(pts.get(str(k), 0)), draw_id=d.id, rolled_at=d.created_at,
            ))
        for i in range(0, len(rows), 5000):
            op.bulk_insert(rolls, rows[i:i + 5000])
    op.drop_column("gacha_draws", "pt_total")
    op.drop_column("gacha_draws", "roll_count")
    op.drop_column("gacha_draws", "first_roll")
    op.drop_column("gacha_draws", "seq")
