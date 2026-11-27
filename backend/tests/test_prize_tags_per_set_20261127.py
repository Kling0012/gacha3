"""レアリティはガチャごと（2026-11-27 利用者「レアリティはガチャ設定で統一するべき」「ガチャごとに独立」）。"""
import importlib.util
import json
import pathlib

import sqlalchemy as sa


def H(token):
    return {"Authorization": f"Bearer {token}"}


async def _tags(client, h, pid, sid=None):
    q = f"?gacha_set_id={sid}" if sid is not None else ""
    return {t["name"]: t for t in (await client.get(f"/api/projects/{pid}/tags{q}", headers=h)).json()["items"]}


async def _set(client, h, pid, name, **kw):
    r = await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": name, "draw_mode": "repeatable", **kw}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_two_sets_edit_independently(client, test_user_token):
    h = H(test_user_token)
    pid = (await client.post("/api/projects", json={"name": "P"}, headers=h)).json()["id"]
    a = await _set(client, h, pid, "A", tags=[{"name": "SSR", "color": "#f59e0b", "sort_order": 2}, {"name": "N", "color": "#64748b", "sort_order": 1}])
    # 渡さなければいちばん新しいガチャの物を写す（分ける前と同じ一覧が出る）
    b = await _set(client, h, pid, "B")
    ta, tb = await _tags(client, h, pid, a), await _tags(client, h, pid, b)
    assert set(ta) == set(tb) == {"SSR", "N"}
    assert ta["SSR"]["id"] != tb["SSR"]["id"] and tb["SSR"]["gacha_set_id"] == b and tb["SSR"]["color"] == "#f59e0b"

    # A だけ変える・足す・消す。B は変わらない
    assert (await client.patch(f"/api/projects/{pid}/tags/{ta['SSR']['id']}", json={"name": "UR", "color": "#ef4444"}, headers=h)).status_code == 200
    assert (await client.post(f"/api/projects/{pid}/tags", json={"name": "LR", "sort_order": 3, "gacha_set_id": a}, headers=h)).status_code == 201
    assert (await client.delete(f"/api/projects/{pid}/tags/{ta['N']['id']}", headers=h)).status_code == 204
    assert set(await _tags(client, h, pid, a)) == {"UR", "LR"}
    tb2 = await _tags(client, h, pid, b)
    assert {k: (v["color"], v["sort_order"]) for k, v in tb2.items()} == {"SSR": ("#f59e0b", 2), "N": ("#64748b", 1)}
    # 同じ名前は別のガチャなら作れる、同じガチャの中では作れない
    assert (await client.post(f"/api/projects/{pid}/tags", json={"name": "LR", "sort_order": 3, "gacha_set_id": b}, headers=h)).status_code == 201
    assert (await client.post(f"/api/projects/{pid}/tags", json={"name": "LR", "sort_order": 4, "gacha_set_id": b}, headers=h)).status_code == 400


async def test_prize_tag_from_other_set_is_mapped(client, test_user_token):
    h = H(test_user_token)
    pid = (await client.post("/api/projects", json={"name": "P"}, headers=h)).json()["id"]
    a = await _set(client, h, pid, "A", tags=[{"name": "SR", "color": "#7c3aed", "sort_order": 1}])
    b = await _set(client, h, pid, "B", tags=[])
    sr_a = (await _tags(client, h, pid, a))["SR"]["id"]
    # 古い画面が別のガチャのレアリティを送っても、このガチャの物に合わせる（A の物は付けない）
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{b}/prizes", json={"name": "x", "weight": 1, "tag_id": sr_a}, headers=h)
    assert r.status_code == 201, r.text
    tb = await _tags(client, h, pid, b)
    assert r.json()["tag_id"] == tb["SR"]["id"] != sr_a and tb["SR"]["color"] == "#7c3aed"
    # ほかのプロジェクトのガチャには作れない
    other = (await client.post("/api/projects", json={"name": "Q"}, headers=h)).json()["id"]
    assert (await client.post(f"/api/projects/{other}/tags", json={"name": "Z", "gacha_set_id": a}, headers=h)).status_code == 404


async def test_copy_set_gets_own_tags_and_rules(client, test_user_token):
    h = H(test_user_token)
    pid = (await client.post("/api/projects", json={"name": "P"}, headers=h)).json()["id"]
    a = await _set(client, h, pid, "A", tags=[{"name": "SSR", "sort_order": 2}, {"name": "SR", "sort_order": 1}, {"name": "N", "sort_order": 0}])
    ta = await _tags(client, h, pid, a)
    await client.post(f"/api/projects/{pid}/gacha-sets/{a}/prizes", json={"name": "当たり", "weight": 1, "tag_id": ta["SSR"]["id"]}, headers=h)
    rules = [{"type": "per_draw", "index": 0, "draw_count": 10, "minimum_count": 1, "tag_ids": [ta["SSR"]["id"], ta["SR"]["id"]],
              "ui": {"kind": "tag_at_least", "tag_id": ta["SR"]["id"]}}]
    assert (await client.patch(f"/api/projects/{pid}/gacha-sets/{a}", json={"pity_enabled": True, "pity_rules": rules}, headers=h)).status_code == 200
    c = (await client.post(f"/api/projects/{pid}/gacha-sets/{a}/copy", json={"name": "C"}, headers=h)).json()
    tc = await _tags(client, h, pid, c["id"])
    assert set(tc) == {"SSR", "SR", "N"} and all(tc[n]["id"] != ta[n]["id"] for n in tc)
    assert c["prizes"][0]["tag_id"] == tc["SSR"]["id"]
    r = c["pity_rules"][0]
    assert r["tag_ids"] == [tc["SSR"]["id"], tc["SR"]["id"]] and r["ui"]["tag_id"] == tc["SR"]["id"]
    # 元のガチャは変わらない
    src = (await client.get(f"/api/projects/{pid}/gacha-sets/{a}", headers=h)).json()
    assert src["prizes"][0]["tag_id"] == ta["SSR"]["id"] and src["pity_rules"][0]["tag_ids"] == [ta["SSR"]["id"], ta["SR"]["id"]]
    # コピーを消すとコピーのレアリティだけ消える
    assert (await client.delete(f"/api/projects/{pid}/gacha-sets/{c['id']}", headers=h)).status_code == 204
    assert set(await _tags(client, h, pid, a)) == {"SSR", "SR", "N"}
    assert all(t["gacha_set_id"] == a for t in (await _tags(client, h, pid)).values())


async def test_legacy_project_tags_seed_first_set(client, test_user_token):
    """ガチャの無いプロジェクトのレアリティ（分ける前の残り）は、次に作るガチャに写る"""
    h = H(test_user_token)
    pid = (await client.post("/api/projects", json={"name": "P"}, headers=h)).json()["id"]
    old = (await client.post(f"/api/projects/{pid}/tags", json={"name": "SSR", "color": "#f59e0b", "sort_order": 2}, headers=h)).json()
    assert old["gacha_set_id"] is None
    rules = [{"type": "every_n", "index": 0, "every_n": 10, "quantity": 1, "tag_ids": [old["id"]]}]
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "A", "pity_enabled": True, "pity_rules": rules}, headers=h)).json()
    ts = await _tags(client, h, pid, s["id"])
    assert list(ts) == ["SSR"] and ts["SSR"]["color"] == "#f59e0b"
    # 天井の決まりの参照も写した先に直る
    assert s["pity_rules"][0]["tag_ids"] == [ts["SSR"]["id"]]


def _load_migration():
    p = pathlib.Path(__file__).resolve().parents[1] / "alembic" / "versions" / "2026_11_27_1200-prize_tags_per_set.py"
    spec = importlib.util.spec_from_file_location("mig_prize_tags_per_set", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_migration_copies_project_tags_into_each_set_and_back():
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    mig = _load_migration()
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE gacha_sets (id INTEGER PRIMARY KEY, project_id INTEGER, pity_rules JSON)")
        c.exec_driver_sql("CREATE TABLE prize_tags (id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, name VARCHAR(100) NOT NULL, color VARCHAR(7), "
                          "probability NUMERIC(5,2), sort_order INTEGER NOT NULL DEFAULT 0, created_at DATETIME, "
                          "CONSTRAINT uix_prize_tags_project_name UNIQUE (project_id, name))")
        c.exec_driver_sql("CREATE TABLE gacha_prizes (id INTEGER PRIMARY KEY, gacha_set_id INTEGER, tag_id INTEGER)")
        # プロジェクト 1: ガチャ 2 つが SSR(1)・N(2) を共有。プロジェクト 2: ガチャ無し
        c.exec_driver_sql("INSERT INTO prize_tags (id, project_id, name, color, probability, sort_order) VALUES "
                          "(1, 1, 'SSR', '#f59e0b', 3.00, 2), (2, 1, 'N', '#64748b', NULL, 1), (3, 2, 'R', '#2563eb', NULL, 0)")
        rules = [{"type": "per_draw", "index": 0, "tag_ids": [1], "ui": {"kind": "tag_at_least", "tag_id": 1}}]
        c.execute(sa.text("INSERT INTO gacha_sets (id, project_id, pity_rules) VALUES (10, 1, :r), (11, 1, :r)"), {"r": json.dumps(rules)})
        c.exec_driver_sql("INSERT INTO gacha_prizes (id, gacha_set_id, tag_id) VALUES (100, 10, 1), (101, 10, 2), (102, 11, 1), (103, 11, NULL)")

        with Operations.context(MigrationContext.configure(c)):
            mig.upgrade()

        tags = c.exec_driver_sql("SELECT id, project_id, gacha_set_id, name, color, probability, sort_order FROM prize_tags ORDER BY id").all()
        by = {(t.gacha_set_id, t.name): t for t in tags}
        # 元の行は消さず、いちばん古いガチャが受け持つ（id はそのまま）
        assert by[(10, "SSR")].id == 1 and by[(10, "N")].id == 2
        # 2 つ目のガチャには同じ名前・色・確率・並びの写し
        ssr11, n11 = by[(11, "SSR")], by[(11, "N")]
        assert (ssr11.color, float(ssr11.probability), ssr11.sort_order) == ("#f59e0b", 3.0, 2) and (n11.color, n11.sort_order) == ("#64748b", 1)
        # ガチャの無いプロジェクトの物はそのまま
        assert by[(None, "R")].id == 3
        prizes = dict(c.exec_driver_sql("SELECT id, tag_id FROM gacha_prizes").all())
        assert prizes == {100: 1, 101: 2, 102: ssr11.id, 103: None}
        sets = {r.id: json.loads(r.pity_rules) if isinstance(r.pity_rules, str) else r.pity_rules for r in c.exec_driver_sql("SELECT id, pity_rules FROM gacha_sets")}
        assert sets[10][0]["tag_ids"] == [1] and sets[10][0]["ui"]["tag_id"] == 1
        assert sets[11][0]["tag_ids"] == [ssr11.id] and sets[11][0]["ui"]["tag_id"] == ssr11.id
        # 同じガチャの中では同じ名前を作れない、別のガチャならよい
        try:
            c.exec_driver_sql("INSERT INTO prize_tags (project_id, gacha_set_id, name, sort_order) VALUES (1, 10, 'SSR', 0)")
            raise AssertionError("duplicate allowed")
        except sa.exc.IntegrityError:
            pass

    # 戻す: 写しを元の行へまとめ直す
    with eng.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            mig.downgrade()
        assert [tuple(r) for r in c.exec_driver_sql("SELECT id, name FROM prize_tags ORDER BY id").all()] == [(1, "SSR"), (2, "N"), (3, "R")]
        assert dict(c.exec_driver_sql("SELECT id, tag_id FROM gacha_prizes").all()) == {100: 1, 101: 2, 102: 1, 103: None}
        r11 = c.exec_driver_sql("SELECT pity_rules FROM gacha_sets WHERE id = 11").scalar_one()
        r11 = json.loads(r11) if isinstance(r11, str) else r11
        assert r11[0]["tag_ids"] == [1] and r11[0]["ui"]["tag_id"] == 1


async def test_patch_rules_with_other_set_tag_is_mapped(client, test_user_token):
    h = H(test_user_token)
    pid = (await client.post("/api/projects", json={"name": "P"}, headers=h)).json()["id"]
    a = await _set(client, h, pid, "A", tags=[{"name": "SSR", "sort_order": 1}])
    b = await _set(client, h, pid, "B")
    ssr_a, ssr_b = (await _tags(client, h, pid, a))["SSR"]["id"], (await _tags(client, h, pid, b))["SSR"]["id"]
    rules = [{"type": "every_n", "index": 0, "every_n": 5, "quantity": 1, "tag_ids": [ssr_a]}]
    j = (await client.patch(f"/api/projects/{pid}/gacha-sets/{b}", json={"pity_enabled": True, "pity_rules": rules}, headers=h)).json()
    assert j["pity_rules"][0]["tag_ids"] == [ssr_b]


async def test_import_old_export_without_gacha_id_gives_each_set_all_tags(client, test_user_token):
    h = H(test_user_token)
    doc = {"format": "gacha3-project", "version": 1, "project": {"name": "古い書き出し"},
           "tags": [{"id": "7", "name": "SSR", "color": "#f59e0b", "sort_order": 2}, {"id": "8", "name": "N", "sort_order": 1}],
           "gachas": [{"id": "1", "name": "A", "draw_mode": "repeatable", "probability_mode": "weight", "status": "draft",
                       "prizes": [{"id": "11", "name": "a", "weight": 1, "is_lose": False, "tag_id": "7"}],
                       "pity_rules": [{"type": "every_n", "index": 0, "every_n": 5, "quantity": 1, "tag_ids": ["7"]}]},
                      {"id": "2", "name": "B", "draw_mode": "repeatable", "probability_mode": "weight", "status": "draft",
                       "prizes": [{"id": "21", "name": "b", "weight": 1, "is_lose": False, "tag_id": "8"}]}]}
    from app.services import project_io
    doc["version"] = project_io.VERSION
    r = await client.post("/api/projects/import", json={"document": doc}, headers=h)
    assert r.status_code == 201, r.text
    pid = r.json()["project_id"]
    sets = {s["name"]: s for s in (await client.get(f"/api/projects/{pid}/gacha-sets", headers=h)).json()["items"]}
    for name in ("A", "B"):
        ts = await _tags(client, h, pid, sets[name]["id"])
        assert set(ts) == {"SSR", "N"} and ts["SSR"]["color"] == "#f59e0b"
    ta, tb = await _tags(client, h, pid, sets["A"]["id"]), await _tags(client, h, pid, sets["B"]["id"])
    assert sets["A"]["prizes"][0]["tag_id"] == ta["SSR"]["id"] and sets["A"]["pity_rules"][0]["tag_ids"] == [ta["SSR"]["id"]]
    assert sets["B"]["prizes"][0]["tag_id"] == tb["N"]["id"]
    # 書き出し直すと、各レアリティにガチャの印が付く
    out = (await client.get(f"/api/projects/{pid}/export", headers=h)).json()
    assert sorted(t["gacha_id"] for t in out["tags"]) == sorted([str(sets["A"]["id"])] * 2 + [str(sets["B"]["id"])] * 2)


async def test_delete_set_and_project_with_foreign_keys(client, test_user_token, db_session):
    """レアリティはガチャを指すので、ガチャ・プロジェクトを消す時はレアリティを先に消す（Postgres と同じく外部キーを効かせて確かめる）"""
    from sqlalchemy import text
    await db_session.execute(text("PRAGMA foreign_keys=ON"))
    h = H(test_user_token)
    pid = (await client.post("/api/projects", json={"name": "P"}, headers=h)).json()["id"]
    a = await _set(client, h, pid, "A", tags=[{"name": "SSR", "sort_order": 1}, {"name": "N", "sort_order": 0}])
    b = await _set(client, h, pid, "B")
    ta = await _tags(client, h, pid, a)
    await client.post(f"/api/projects/{pid}/gacha-sets/{a}/prizes", json={"name": "x", "weight": 1, "tag_id": ta["SSR"]["id"]}, headers=h)
    c = (await client.post(f"/api/projects/{pid}/gacha-sets/{a}/copy", json={"name": "C"}, headers=h)).json()["id"]
    assert (await client.delete(f"/api/projects/{pid}/gacha-sets/{c}", headers=h)).status_code == 204
    assert (await client.delete(f"/api/projects/{pid}", headers=h)).status_code in (200, 204)
    assert (await db_session.execute(text("SELECT count(*) FROM prize_tags WHERE project_id = :p"), {"p": pid})).scalar_one() == 0
    assert (await db_session.execute(text("SELECT count(*) FROM gacha_sets WHERE id IN (:a, :b)"), {"a": a, "b": b})).scalar_one() == 0


async def test_admin_delete_user_with_per_set_tags(client, test_user_token, test_user, super_admin_token, db_session):
    from sqlalchemy import text
    await db_session.execute(text("PRAGMA foreign_keys=ON"))
    h = H(test_user_token)
    pid = (await client.post("/api/projects", json={"name": "P"}, headers=h)).json()["id"]
    await _set(client, h, pid, "A", tags=[{"name": "SSR", "sort_order": 1}])
    await _set(client, h, pid, "B")
    r = await client.delete(f"/api/auth/admin/users/{test_user.id}", headers=H(super_admin_token))
    assert r.status_code == 200, r.text
    assert (await db_session.execute(text("SELECT count(*) FROM prize_tags WHERE project_id = :p"), {"p": pid})).scalar_one() == 0
