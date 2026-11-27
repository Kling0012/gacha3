"""レアリティをガチャごとにする（prize_tags.gacha_set_id を足す）。

2026-11-27 利用者「レアリティはガチャ設定で統一するべき」「ガチャごとに独立」。

足すだけで、今ある値の意味は変えない:
- prize_tags に gacha_set_id（空を許す）を足す。
- プロジェクトのレアリティは、そのプロジェクトの全部のガチャへ写す（分ける前はどのガチャも同じ一覧を見ていたので、
  各ガチャの設定に同じ一覧が出るようにする）。いちばん古いガチャは元の行をそのまま受け持つ（id は変わらない）。
  2 つ目からのガチャには同じ名前・色・確率・並びの写しを作り、そのガチャの景品と天井の決まりの参照だけを写しへ付け替える。
  引いた記録は景品を指していて、景品のレアリティの名前・色・並びは写しでも同じなので、受け取りページ・履歴の見え方は変わらない。
- ガチャの無いプロジェクトのレアリティはそのまま（次に作るガチャの雛形になる）。行は 1 つも消さない。
- 名前の重なりの縛りを「プロジェクトの中」から「ガチャの中」（分ける前の残りはプロジェクトの中）に変える。

Revision ID: prize_tags_per_set_001
Revises: billing_idempotency_001
Create Date: 2026-11-27 12:00:00
"""
import copy

import sqlalchemy as sa
from alembic import op

revision = "prize_tags_per_set_001"
down_revision = "billing_idempotency_001"
branch_labels = None
depends_on = None

tags_t = sa.table(
    "prize_tags",
    sa.column("id", sa.Integer), sa.column("project_id", sa.Integer), sa.column("gacha_set_id", sa.Integer),
    sa.column("name", sa.String), sa.column("color", sa.String), sa.column("probability", sa.Numeric),
    sa.column("sort_order", sa.Integer), sa.column("created_at", sa.DateTime(timezone=True)),
)
sets_t = sa.table("gacha_sets", sa.column("id", sa.Integer), sa.column("project_id", sa.Integer), sa.column("pity_rules", sa.JSON))
prizes_t = sa.table("gacha_prizes", sa.column("id", sa.Integer), sa.column("gacha_set_id", sa.Integer), sa.column("tag_id", sa.Integer))


def remap_rules(rules, m):
    """天井の決まりの tag_ids と画面用の ui.tag_id を付け替える。付け替え先の無い値はそのまま"""
    if not rules:
        return rules, False
    out, changed = copy.deepcopy(rules), False
    for r in out:
        if not isinstance(r, dict):
            continue
        if r.get("tag_ids"):
            new = [m.get(x, x) for x in r["tag_ids"]]
            changed |= new != r["tag_ids"]
            r["tag_ids"] = new
        ui = r.get("ui")
        if isinstance(ui, dict) and ui.get("tag_id") in m:
            ui["tag_id"] = m[ui["tag_id"]]
            changed = True
    return out, changed


def upgrade() -> None:
    bind = op.get_bind()
    sqlite = bind.dialect.name == "sqlite"

    if sqlite:
        with op.batch_alter_table("prize_tags") as b:
            b.add_column(sa.Column("gacha_set_id", sa.Integer(), sa.ForeignKey("gacha_sets.id", name="fk_prize_tags_gacha_set_id"), nullable=True))
            b.drop_constraint("uix_prize_tags_project_name", type_="unique")
    else:
        op.add_column("prize_tags", sa.Column("gacha_set_id", sa.Integer(), sa.ForeignKey("gacha_sets.id", name="fk_prize_tags_gacha_set_id"), nullable=True))
        op.drop_constraint("uix_prize_tags_project_name", "prize_tags", type_="unique")
    op.create_index("ix_prize_tags_gacha_set_id", "prize_tags", ["gacha_set_id"])
    op.create_index("uix_prize_tags_project_name_legacy", "prize_tags", ["project_id", "name"], unique=True,
                    postgresql_where=sa.text("gacha_set_id IS NULL"), sqlite_where=sa.text("gacha_set_id IS NULL"))
    op.create_index("uix_prize_tags_set_name", "prize_tags", ["gacha_set_id", "name"], unique=True,
                    postgresql_where=sa.text("gacha_set_id IS NOT NULL"), sqlite_where=sa.text("gacha_set_id IS NOT NULL"))

    pids = [r[0] for r in bind.execute(sa.select(tags_t.c.project_id).distinct().where(tags_t.c.gacha_set_id.is_(None)))]
    for pid in pids:
        tags = bind.execute(
            sa.select(tags_t).where(tags_t.c.project_id == pid, tags_t.c.gacha_set_id.is_(None)).order_by(tags_t.c.sort_order, tags_t.c.id)
        ).mappings().all()
        sets = bind.execute(sa.select(sets_t.c.id, sets_t.c.pity_rules).where(sets_t.c.project_id == pid).order_by(sets_t.c.id)).all()
        if not tags or not sets:
            continue
        first, rest = sets[0], sets[1:]
        # いちばん古いガチャは元の行を受け持つ（id はそのまま、景品・天井の参照も変わらない）
        bind.execute(sa.update(tags_t).where(tags_t.c.id.in_([t["id"] for t in tags])).values(gacha_set_id=first.id))
        for s in rest:
            m = {}
            for t in tags:
                new_id = bind.execute(
                    sa.insert(tags_t).values(project_id=pid, gacha_set_id=s.id, name=t["name"], color=t["color"],
                                             probability=t["probability"], sort_order=t["sort_order"], created_at=t["created_at"])
                    .returning(tags_t.c.id)
                ).scalar_one()
                m[t["id"]] = new_id
            for old, new in m.items():
                bind.execute(sa.update(prizes_t).where(prizes_t.c.gacha_set_id == s.id, prizes_t.c.tag_id == old).values(tag_id=new))
            rules, changed = remap_rules(s.pity_rules, m)
            if changed:
                bind.execute(sa.update(sets_t).where(sets_t.c.id == s.id).values(pity_rules=rules))


def downgrade() -> None:
    """プロジェクトの中で同じ名前のレアリティを 1 つ（いちばん小さい id）にまとめ、景品・天井の参照をそこへ戻す。"""
    bind = op.get_bind()
    sqlite = bind.dialect.name == "sqlite"
    rows = bind.execute(sa.select(tags_t.c.id, tags_t.c.project_id, tags_t.c.name).order_by(tags_t.c.id)).all()
    keep, m = {}, {}
    for r in rows:
        k = (r.project_id, r.name)
        if k in keep:
            m[r.id] = keep[k]
        else:
            keep[k] = r.id
    for old, new in m.items():
        bind.execute(sa.update(prizes_t).where(prizes_t.c.tag_id == old).values(tag_id=new))
    if m:
        for s in bind.execute(sa.select(sets_t.c.id, sets_t.c.pity_rules)).all():
            rules, changed = remap_rules(s.pity_rules, m)
            if changed:
                bind.execute(sa.update(sets_t).where(sets_t.c.id == s.id).values(pity_rules=rules))
        bind.execute(sa.delete(tags_t).where(tags_t.c.id.in_(list(m))))
    op.drop_index("uix_prize_tags_set_name", table_name="prize_tags")
    op.drop_index("uix_prize_tags_project_name_legacy", table_name="prize_tags")
    op.drop_index("ix_prize_tags_gacha_set_id", table_name="prize_tags")
    if sqlite:
        with op.batch_alter_table("prize_tags") as b:
            b.drop_column("gacha_set_id")
            b.create_unique_constraint("uix_prize_tags_project_name", ["project_id", "name"])
    else:
        op.drop_constraint("fk_prize_tags_gacha_set_id", "prize_tags", type_="foreignkey")
        op.drop_column("prize_tags", "gacha_set_id")
        op.create_unique_constraint("uix_prize_tags_project_name", "prize_tags", ["project_id", "name"])
