"""P0 の通し: pt の換算・天井の決まり（per_draw・every_n・total_count・total_pt）・ローカルの取り込み（pt・天井・引いた記録）。"""
from sqlalchemy import select

from app.models.gacha import GachaRoll


async def _setup(client, token, pid, *, rules=None, pt_per_roll=100, bundle=(11, 1000), weights=(1000, 1), bundles=None):
    h = {"Authorization": f"Bearer {token}"}
    n = (await client.post(f"/api/projects/{pid}/tags", json={"name": "N", "sort_order": 0}, headers=h)).json()
    ssr = (await client.post(f"/api/projects/{pid}/tags", json={"name": "SSR", "sort_order": 3}, headers=h)).json()
    body = {"name": "通し", "draw_mode": "repeatable", "probability_mode": "weight", "pt_per_roll": pt_per_roll}
    if bundles is not None:
        body["bundles"] = bundles
    elif bundle:
        body["bundles"] = [{"pt": bundle[1], "rolls": bundle[0]}]
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json=body, headers=h)).json()
    assert "id" in s, s
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"

    async def text(label):
        return (await client.post(f"/api/projects/{pid}/files/text", json={"label": label, "content": label}, headers=h)).json()["id"]
    common = (await client.post(f"{base}/prizes", json={"name": "ふつう", "weight": weights[0], "tag_id": n["id"], "file_id": await text("ふつう")}, headers=h)).json()
    rare = (await client.post(f"{base}/prizes", json={"name": "レア", "weight": weights[1], "tag_id": ssr["id"], "file_id": await text("レア")}, headers=h)).json()
    if rules is not None:
        rules = rules(n=n, ssr=ssr, common=common, rare=rare)
        r = await client.patch(base, json={"pity_enabled": True, "pity_rules": rules}, headers=h)
        assert r.status_code == 200, r.text
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    return base, h, {"n": n, "ssr": ssr, "common": common, "rare": rare}


async def test_pt_converts_with_bundle_and_records_spent_once(client, test_user_token, test_project, test_target, db_session):
    base, h, _ = await _setup(client, test_user_token, test_project.id)
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "pt": 2150}, headers=h)
    assert r.status_code == 200, r.text
    d = r.json()
    assert (d["total_rolls"], d["pt_spent"], d["pt_leftover"], d["paid_rolls"]) == (23, 2100, 50, 23)
    rolls = (await db_session.execute(select(GachaRoll).where(GachaRoll.target_id == test_target.id))).scalars().all()
    assert sum(x.pt_spent for x in rolls) == 2100 and len(rolls) == 23
    t = (await client.get(f"/api/projects/{test_project.id}/targets", headers=h)).json()
    assert t["items"][0]["total_pt_spent"] == 2100


async def test_pt_with_two_bundles_matches_spec_table(client, test_user_token, test_project, test_target):
    base, h, _ = await _setup(client, test_user_token, test_project.id, pt_per_roll=300,
                              bundles=[{"pt": 3000, "rolls": 11}, {"pt": 5000, "rolls": 20}])
    s = (await client.get(base, headers=h)).json()
    assert s["bundles"] == [{"pt": 3000, "rolls": 11}, {"pt": 5000, "rolls": 20}]
    d = (await client.post(f"{base}/test-roll?detail=rolls", json={"target_id": test_target.id, "pt": 8000}, headers=h)).json()
    assert (d["paid_rolls"], d["pt_spent"], d["pt_leftover"]) == (31, 8000, 0)
    r = await client.patch(base, json={"bundles": [{"pt": 3300, "rolls": 11}]}, headers=h)
    assert r.status_code == 422  # 損になるまとめ買い


async def test_pt_not_enough_is_422(client, test_user_token, test_project, test_target):
    base, h, _ = await _setup(client, test_user_token, test_project.id)
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "pt": 50}, headers=h)
    assert r.status_code == 422


async def test_per_draw_guarantees_tag(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(
        client, test_user_token, test_project.id, weights=(100000, 1),
        rules=lambda **k: [{"type": "per_draw", "index": 0, "draw_count": 10, "minimum_count": 2, "tag_ids": [k["ssr"]["id"]]}],
    )
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 10}, headers=h)).json()
    assert d["total_rolls"] == 10
    rare = [x for x in d["results"] if x["prize_id"] == ids["rare"]["id"]]
    assert len(rare) >= 2 and all(x["is_pity"] for x in rare)
    # 9 連では効かない
    d = (await client.post(f"{base}/test-roll?detail=rolls", json={"target_id": test_target.id, "count": 9}, headers=h)).json()
    assert not any(x["is_pity"] for x in d["results"])


async def test_every_n_and_total_count_add_bonus(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(
        client, test_user_token, test_project.id,
        rules=lambda **k: [
            {"type": "every_n", "index": 0, "every_n": 5, "prize_ids": [k["rare"]["id"]]},
            {"type": "total_count", "index": 1, "total_count": 12, "prize_ids": [k["rare"]["id"]], "quantity": 2},
        ],
    )
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 10}, headers=h)).json()
    assert d["total_rolls"] == 12  # 5・10 で 1 個ずつ
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 3}, headers=h)).json()
    # 累計 10→13: every_n は 0 回、total_count 12 を初めてまたいで 2 個
    assert d["total_rolls"] == 5
    assert sum(1 for x in d["results"] if x["is_pity"]) == 2


async def test_total_pt_once(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(
        client, test_user_token, test_project.id, bundle=None,
        rules=lambda **k: [{"type": "total_pt", "index": 0, "n": 500, "prize_ids": [k["rare"]["id"]]}],
    )
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "pt": 300}, headers=h)).json()
    assert not any(x["is_pity"] for x in d["results"])
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "pt": 300}, headers=h)).json()
    assert sum(1 for x in d["results"] if x["is_pity"]) == 1
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "pt": 300}, headers=h)).json()
    assert not any(x["is_pity"] for x in d["results"])


async def test_haipos_only(client, test_user_token, test_project, test_target):
    base, h, _ = await _setup(client, test_user_token, test_project.id)
    await client.patch(base, json={"free_roll_count": 3}, headers=h)
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "haipos": True}, headers=h)).json()
    assert d["total_rolls"] == 3 and d["haipos_rolls"] == 3 and d["paid_rolls"] == 0


def _local_doc():
    return {
        "format": "gacha3-local", "version": 1,
        "project": {"name": "端末から"},
        "tags": [{"local_id": "t1", "name": "SSR", "color": "#f59e0b", "probability": 3.0, "sort_order": 3}],
        "listeners": [{"local_id": "l1", "name": "リスナーA"}],
        "gachas": [{
            "local_id": "g1", "name": "11月", "draw_mode": "repeatable", "probability_mode": "weight",
            "pity_enabled": False, "pity_count": None,
            "pt_per_roll": 100, "bundles": [{"pt": 1000, "rolls": 11}], "completion_pt": 5000, "free_roll_count": 1,
            "pity_rules": [{"type": "per_draw", "draw_count": 11, "minimum_count": 1, "tag_local_ids": ["t1"]}],
            "activate": True,
            "prizes": [
                {"local_id": "p1", "name": "ボイス", "tag_local_id": "t1", "weight": 1, "is_lose": False},
                {"local_id": "p2", "name": "ハズレ", "weight": 9, "is_lose": True},
            ],
        }],
        "draws": [{"local_id": "d1", "gacha_local_id": "g1", "listener_local_id": "l1", "kind": "pt", "pt_spent": 1000,
                   "at": "2026-11-20T13:05:00+09:00",
                   "results": [{"prize_local_id": "p1", "is_pity": True}] + [{"prize_local_id": "p2"}] * 10}],
    }


async def test_import_local_keeps_pt_rules_and_draws(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    doc = _local_doc()
    doc["with_text_prizes"] = True
    r = await client.post("/api/projects/import/local", json=doc, headers=h)
    assert r.status_code == 201, r.text
    m = r.json()
    pid, sid = m["project_id"], m["id_mappings"]["gachas"]["g1"]
    s = (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}", headers=h)).json()
    assert (s["pt_per_roll"], s["bundles"], s["completion_pt"], s["free_roll_count"], s["status"]) == (100, [{"pt": 1000, "rolls": 11}], 5000, 1, "active")
    assert s["pity_rules"][0]["tag_ids"] == [m["id_mappings"]["tags"]["t1"]] and s["pity_enabled"]
    t = (await client.get(f"/api/projects/{pid}/targets", headers=h)).json()["items"][0]
    assert t["total_pt_spent"] == 1000
    hist = (await client.get(f"/api/projects/{pid}/gacha-history", headers=h)).json()
    assert hist["total"] == 11
    # そのまま続きを回せる
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll?detail=rolls", json={"target_id": t["id"], "pt": 1000}, headers=h)
    assert r.status_code == 200 and r.json()["total_rolls"] == 11
    # 受け取りページにローカルで当たった景品が出る
    dl = (await client.get(f"/api/dl/{t['dl_token']}")).json()
    names = [x["original_name"] for x in dl["text_entries"]]
    assert "ボイス" in names and dl["text_entries"][0]["tag_color"] == "#f59e0b"


async def test_import_local_bad_rule_ref_writes_nothing(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    doc = _local_doc()
    doc["gachas"][0]["pity_rules"][0]["tag_local_ids"] = ["nope"]
    assert (await client.post("/api/projects/import/local", json=doc, headers=h)).status_code == 422
    doc = _local_doc()
    doc["draws"][0]["results"][0]["prize_local_id"] = "nope"
    assert (await client.post("/api/projects/import/local", json=doc, headers=h)).status_code == 422
    assert (await client.get("/api/projects/user/my-projects", headers=h)).json()["projects"] == []


async def test_patch_null_clears_and_prize_add_after_activate(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(client, test_user_token, test_project.id)
    await client.patch(base, json={"completion_pt": 5000, "free_roll_count": 2}, headers=h)
    r = await client.patch(base, json={"pt_per_roll": None, "bundles": None, "completion_pt": None, "free_roll_count": None}, headers=h)
    assert r.status_code == 200, r.text
    s = r.json()
    assert (s["pt_per_roll"], s["bundles"], s["completion_pt"], s["free_roll_count"]) == (None, [], None, 0)
    # 有効化した後でも、回す前なら景品を足せる
    f = (await client.post(f"/api/projects/{test_project.id}/files/text", json={"label": "追加", "content": "追加"}, headers=h)).json()
    r = await client.post(f"{base}/prizes", json={"name": "追加", "weight": 1, "file_id": f["id"]}, headers=h)
    assert r.status_code == 201, r.text
    await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 1}, headers=h)
    r = await client.post(f"{base}/prizes", json={"name": "後から", "weight": 1, "file_id": f["id"]}, headers=h)
    assert r.status_code == 400


async def test_per_draw_with_prize_ids_and_history_is_pity(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(
        client, test_user_token, test_project.id, weights=(100000, 1),
        rules=lambda **k: [{"type": "per_draw", "index": 0, "draw_count": 5, "minimum_count": 1, "prize_ids": [k["rare"]["id"]]}],
    )
    d = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 5}, headers=h)).json()
    assert any(x["prize_id"] == ids["rare"]["id"] and x["is_pity"] for x in d["results"])
    hist = (await client.get(f"/api/projects/{test_project.id}/gacha-history", headers=h)).json()
    assert sum(1 for x in hist["items"] if x["is_pity"]) >= 1
