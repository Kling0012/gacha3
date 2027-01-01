"""#228: 端末からの取り込みで、記録から消えた分の累計（tallies）を開始値として持つ。
対応表は frontend/tests/fixtures/import-tally.json（端末の試験 importTally.test.ts と同じ物）。
天井の累計・pt・配ポス・在庫・引切の数えは「記録＋開始値」。記録の一覧・履歴・集計には出さない。"""
import copy
import json
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy import func, select, text

from app.models.file import File
from app.models.gacha import GachaDraw, GachaDrawItem, GachaPrize, GachaRoll
from app.services import roll_store
from tests.test_pity_parity_124 import _use_rng

FX = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/fixtures/import-tally.json").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


async def _import(client, h, body):
    r = await client.post("/api/projects/import/local", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _rows():
    return [(g, l, row) for g, by in FX["expect"].items() if g not in ("stock_left", "next") for l, row in by.items()]


async def test_import_with_tallies_counts_from_start(client, db_session, test_user_token, monkeypatch):
    """(a) 取り込んだ後の数えが表の expect と同じ（pt はコンプの pt を入れない端末の pt、#560）。"""
    h = H(test_user_token)
    out = await _import(client, h, FX["body"])
    pid, m = out["project_id"], out["id_mappings"]
    back = {v: k for k, v in m["prizes"].items()}
    for g, l, want in _rows():
        r = await client.get(f"/api/projects/{pid}/gacha-sets/{m['gachas'][g]}/progress", params={"target_id": m["listeners"][l]}, headers=h)
        assert r.status_code == 200, r.text
        p = r.json()
        got = {"paid": p["rolls"], "pt": p["pt_spent"], "owned": sorted(back[i] for i in p["owned_prize_ids"]), "exhaustible_left": p["remaining"]}
        assert got == {k: want[k] for k in got}, f"{g} {l}"

    for local, left in FX["expect"]["stock_left"].items():
        fid = await db_session.scalar(select(GachaPrize.file_id).where(GachaPrize.id == m["prizes"][local]))
        assert await db_session.scalar(select(File.stock_quantity).where(File.id == fid)) == left, local

    # 配ポスを使った人（開始値だけ・記録の両方）は、もう配ポス付きで引けない
    for g, l, want in _rows():
        if want["haipos_used"]:
            r = await client.post(f"/api/projects/{pid}/gacha-sets/{m['gachas'][g]}/roll", json={"target_id": m["listeners"][l], "count": 1, "haipos": True}, headers=h)
            assert r.status_code == 409, (g, l, r.text)

    nx = FX["expect"]["next"]
    _use_rng(monkeypatch, [0])
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{m['gachas'][nx['gacha']]}/roll?detail=rolls",
                          json={"target_id": m["listeners"][nx["listener"]], "count": nx["count"]}, headers=h)
    assert r.status_code == 200, r.text
    assert sorted(x["pity_rule_index"] for x in r.json()["results"] if x["is_pity"] and x.get("pity_rule_index") is not None) == nx["fired"]


async def test_old_body_counts_only_records(client, db_session, test_user_token):
    """(b) 前の形（tallies・paid_rolls 無し）も取り込め、数えは記録だけ。"""
    h = H(test_user_token)
    out = await _import(client, h, FX["body_old"])
    pid, m = out["project_id"], out["id_mappings"]
    g1, l1 = m["gachas"]["g1"], m["listeners"]["l1"]
    p = (await client.get(f"/api/projects/{pid}/gacha-sets/{g1}/progress", params={"target_id": l1}, headers=h)).json()
    # 記録の d3（1 連）・d1（5 連、確定枠は印が無いので数えない）だけ。pt は記録だけで、コンプの pt は数えない（#560）
    assert p["rolls"] == 5 and p["pt_spent"] == 600
    g2 = m["gachas"]["g2"]
    p = (await client.get(f"/api/projects/{pid}/gacha-sets/{g2}/progress", params={"target_id": l1}, headers=h)).json()
    assert p == {"target_id": l1, "rolls": 0, "pt_spent": 0, "owned_prize_ids": [], "remaining": 3}


async def test_start_values_stay_out_of_records(client, db_session, test_user_token):
    """(c) 開始値は履歴・rolls_for・ガチャ一覧の連数に出ず、ダミーの引きの行も作らない。イベントを消すと一緒に消える。"""
    await db_session.execute(text("PRAGMA foreign_keys=ON"))
    h = H(test_user_token)
    seen = []
    for body in (FX["body"], FX["body_old"]):
        # 行は印ごとに分かれるので、引きの数と連数の和で比べる
        size = lambda: [select(func.count()).select_from(GachaRoll), select(func.count()).select_from(GachaDraw),
                        select(func.coalesce(func.sum(GachaDrawItem.count), 0))]
        before = [await db_session.scalar(q) for q in size()]
        out = await _import(client, h, body)
        pid, m = out["project_id"], out["id_mappings"]
        after = [await db_session.scalar(q) for q in size()]
        hist = (await client.get(f"/api/projects/{pid}/gacha-history", headers=h)).json()["total"]
        sets = {s["name"]: s["roll_count"] for s in (await client.get(f"/api/projects/{pid}/gacha-sets", headers=h)).json()["items"]}
        views = len(await roll_store.rolls_for(db_session, gacha_set_ids=list(m["gachas"].values())))
        seen.append(tuple(a - b for a, b in zip(after, before)) + (hist, sets, views))
    assert seen[0] == seen[1]
    assert seen[0][0] == 0 and seen[0][1] == len(FX["body"]["draws"])
    assert seen[0][2] == seen[0][3] == seen[0][5] == sum(len(d["results"]) for d in FX["body"]["draws"])

    n = (await db_session.execute(text("SELECT count(*) FROM gacha_target_tallies WHERE gacha_set_id IN (SELECT id FROM gacha_sets WHERE project_id = :p)"), {"p": pid})).scalar_one()
    out = await _import(client, h, FX["body"])
    pid = out["project_id"]
    q = text("SELECT count(*) FROM gacha_target_tallies WHERE gacha_set_id IN (:a, :b)")
    ids = {"a": out["id_mappings"]["gachas"]["g1"], "b": out["id_mappings"]["gachas"]["g2"]}
    assert n == 0 and (await db_session.execute(q, ids)).scalar_one() == 2
    assert (await client.delete(f"/api/projects/{pid}", headers=h)).status_code in (200, 204)
    assert (await db_session.execute(q, ids)).scalar_one() == 0


@pytest.mark.parametrize("bad", [
    {"gX": {"l1": {"paid": 1, "pt": 0, "haipos": 0, "prizes": {}}}},
    {"g1": {"lX": {"paid": 1, "pt": 0, "haipos": 0, "prizes": {}}}},
    {"g1": {"l1": {"paid": 1, "pt": 0, "haipos": 0, "prizes": {"q1": 1}}}},  # 別のガチャの景品
])
async def test_unknown_refs_in_tallies_write_nothing(client, db_session, test_user_token, bad):
    """(d) 知らないガチャ・メンバー・景品を指す累計は 422 で、何も書かない（記録と同じ全部か無し）。"""
    from app.models.project import Project
    h = H(test_user_token)
    before = await db_session.scalar(select(func.count()).select_from(Project))
    body = copy.deepcopy(FX["body"])
    body["tallies"] = bad
    r = await client.post("/api/projects/import/local", json=body, headers=h)
    assert r.status_code == 422, r.text
    assert await db_session.scalar(select(func.count()).select_from(Project)) == before


def test_migration_target_tallies_adds_and_drops_table():
    """(e) migration target_tallies_001（revision ID で引く）: 表を足し、戻すと消える。"""
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory

    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))
    revs = {r.revision: r for r in ScriptDirectory.from_config(cfg).walk_revisions()}
    assert "target_tallies_001" in revs
    mig = revs["target_tallies_001"].module
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE gacha_sets (id INTEGER PRIMARY KEY)")
        c.exec_driver_sql("CREATE TABLE targets (id INTEGER PRIMARY KEY)")
        c.exec_driver_sql("INSERT INTO gacha_sets (id) VALUES (1)")
        c.exec_driver_sql("INSERT INTO targets (id) VALUES (2)")
        with Operations.context(MigrationContext.configure(c)):
            mig.upgrade()
        c.exec_driver_sql("INSERT INTO gacha_target_tallies (gacha_set_id, target_id, prizes) VALUES (1, 2, '{}')")
        row = c.exec_driver_sql("SELECT paid_rolls, pt_spent, haipos_used, source, created_at FROM gacha_target_tallies").one()
        assert tuple(row[:4]) == (0, 0, 0, "local_import") and row[4] is not None
        with pytest.raises(sa.exc.IntegrityError):
            c.exec_driver_sql("INSERT INTO gacha_target_tallies (gacha_set_id, target_id, prizes) VALUES (1, 2, '{}')")
    with eng.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            mig.downgrade()
        assert "gacha_target_tallies" not in sa.inspect(c).get_table_names()


async def test_new_person_test_roll_has_no_start_values(client, db_session, test_user_token):
    """まだいない人の試し引きは開始値 0。ほかの人の累計をその人の分にしない。"""
    h = H(test_user_token)
    out = await _import(client, h, FX["body"])
    pid, m = out["project_id"], out["id_mappings"]
    # 引切（1 人ごと、景品 3 個）: l1 の開始値で q1 が出ていても、新しい人は 3 個全部引ける
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{m['gachas']['g2']}/test-roll", json={"name": "新しい人", "count": 3}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["total_rolls"] == 3
    assert await roll_store.count_paid(db_session, m["gachas"]["g1"], None) == 0


def _one_gacha_body(draw_mode, prizes, tallies_prizes, **gacha):
    """開始値だけで景品を持つ人 l1 の本文。prizes = 景品の local の列（全部重み 100）。"""
    body = copy.deepcopy(FX["body"])
    body["draws"] = []
    g = copy.deepcopy(body["gachas"][1])
    g.update(draw_mode=draw_mode, **gacha)
    g["prizes"] = [dict(g["prizes"][0], local_id=x, name=x) for x in prizes]
    body["gachas"] = [g]
    body["tallies"] = {"g2": {"l1": {"paid": 1, "pt": 0, "haipos": 0, "prizes": tallies_prizes}}}
    return body


async def test_start_owned_prize_is_not_new_and_not_given_again(client, test_user_token, monkeypatch):
    """開始値で持っている景品は「新しい」と出さず、試し引きの残り全部確定でも本番と同じく配らない。"""
    h = H(test_user_token)
    out = await _import(client, h, _one_gacha_body("repeatable", ["q1", "q2"], {"q1": 1}, pity_enabled=True, pity_count=2))
    pid, m = out["project_id"], out["id_mappings"]
    base = f"/api/projects/{pid}/gacha-sets/{m['gachas']['g2']}"
    _use_rng(monkeypatch, [0.9])  # q2 を引く。残り全部確定を越えても q1 は持っているので何も足さない
    body = {"target_id": m["listeners"]["l1"], "count": 1}
    for url in (f"{base}/test-roll?detail=rolls", f"{base}/roll?detail=rolls"):
        r = await client.post(url, json=body, headers=h)
        assert r.status_code == 200, r.text
        assert [x["prize_id"] for x in r.json()["results"]] == [m["prizes"]["q2"]], url
    _use_rng(monkeypatch, [0])  # q1（開始値で持っている）
    r = await client.post(f"{base}/roll?detail=rolls", json=body, headers=h)
    assert r.json()["results"][0]["is_new"] is False


@pytest.mark.parametrize("mode", ["exhaustible_target", "exhaustible_set"])
async def test_history_edit_counts_start_values_in_exhaustible(client, test_user_token, monkeypatch, mode):
    """引切: 開始値で出ている景品は、履歴の直しでも足せない。"""
    h = H(test_user_token)
    out = await _import(client, h, _one_gacha_body(mode, ["q1", "q2", "q3"], {"q1": 1}))
    pid, m = out["project_id"], out["id_mappings"]
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{m['gachas']['g2']}/roll", json={"target_id": m["listeners"]["l1"], "count": 1}, headers=h)
    assert r.status_code == 200, r.text
    d = f"/api/projects/{pid}/draws/d{r.json()['draw_id']}"
    r = await client.post(f"{d}/adjust", json={"prize_id": m["prizes"]["q1"], "count": 1}, headers=h)
    assert r.status_code == 409, r.text


async def test_export_import_keeps_start_values(client, db_session, test_user_token):
    """記録つきの書き出し→読み込みで開始値が消えない（景品の id は付け替える）。"""
    h = H(test_user_token)
    out = await _import(client, h, FX["body"])
    pid = out["project_id"]

    async def state(project_id):
        sets = (await client.get(f"/api/projects/{project_id}/gacha-sets", headers=h)).json()["items"]
        got = {}
        for s in sets:
            base = f"/api/projects/{project_id}/gacha-sets/{s['id']}"
            names = {p["id"]: p["name"] for p in (await client.get(base, headers=h)).json()["prizes"]}
            for t in (await client.get(f"/api/projects/{project_id}/targets", headers=h)).json()["items"]:
                p = (await client.get(f"{base}/progress", params={"target_id": t["id"]}, headers=h)).json()
                start = await roll_store.tally(db_session, s["id"], t["id"])
                got[s["name"], t["name"]] = (p["rolls"], p["pt_spent"], sorted(names[i] for i in p["owned_prize_ids"]), p["remaining"],
                                             start.haipos_used, sorted((names[k], v) for k, v in start.prizes.items()))
        return got

    doc = (await client.get(f"/api/projects/{pid}/export?participants=true&records=true", headers=h)).json()
    imp = await client.post("/api/projects/import", json={"document": doc, "include_participants": True, "include_records": True}, headers=h)
    assert imp.status_code == 201, imp.text
    want = await state(pid)
    assert await state(imp.json()["project_id"]) == want

    # 同じ名前の参加者が 1 つにまとまるときは足し合わせる
    two = copy.deepcopy(doc)
    first = two["records"]["target_tallies"][0]
    twin = next(t for t in two["participants"] if t["id"] == first["participant_id"])
    two["participants"].append(dict(twin, id="twin"))
    two["records"]["target_tallies"].append(dict(first, participant_id="twin"))
    r = await client.post("/api/projects/import", json={"document": two, "include_participants": True, "include_records": True}, headers=h)
    assert r.status_code == 201, r.text

    # 壊れた開始値は何も書かずに断る
    for patch in ({"prizes": {"nope": 1}}, {"paid_rolls": -1}, {"participant_id": "nope"}):
        bad = copy.deepcopy(doc)
        bad["records"]["target_tallies"][0].update(patch)
        r = await client.post("/api/projects/import", json={"document": bad, "include_participants": True, "include_records": True}, headers=h)
        assert r.status_code in (400, 422), (patch, r.text)

    # target_tallies の無い前の書き出しは今まで通り
    del doc["records"]["target_tallies"]
    r = await client.post("/api/projects/import", json={"document": doc, "include_participants": True, "include_records": True}, headers=h)
    assert r.status_code == 201, r.text


async def test_start_only_gacha_is_drawn(client, test_user_token):
    """記録が全部 1000 件の外へ消え、開始値だけを持つガチャも抽選済み。確率に効く変更と出た景品の削除を断る。表示の連数は 0 のまま。"""
    h = H(test_user_token)
    body = copy.deepcopy(FX["body"])
    body["draws"] = [d for d in body["draws"] if d["gacha_local_id"] != "g1"]
    out = await _import(client, h, body)
    pid, m = out["project_id"], out["id_mappings"]
    sid, p1 = m["gachas"]["g1"], m["prizes"]["p1"]
    base = f"/api/projects/{pid}/gacha-sets/{sid}"
    s = (await client.get(base, headers=h)).json()
    assert (s["can_edit"], s["has_rolls"], s["roll_count"]) == (False, True, 0)
    assert (await client.patch(f"{base}/prizes/{p1}", json={"weight": 999}, headers=h)).status_code == 400
    assert (await client.patch(base, json={"pity_enabled": True, "pity_count": 1}, headers=h)).status_code == 400
    assert (await client.delete(f"{base}/prizes/{p1}", headers=h)).status_code == 400
    r = await client.patch(f"{base}/prizes/bulk", json={"ids": [p1], "delete": True}, headers=h)
    assert r.status_code == 200 and r.json()["skipped"] == [p1], r.text
    r = await client.post(f"/api/projects/{pid}/gacha-sets/bulk", json={"ids": [sid], "action": "delete"}, headers=h)
    assert r.status_code == 200 and r.json()["skipped"] == [sid], r.text
