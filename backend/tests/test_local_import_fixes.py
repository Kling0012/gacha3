"""端末→アカウントの取り込みの漏れ（#123 の 1・3・5・6・7）と、公開の既定 OFF（利用者 2026-11-21 16:00）。"""
from sqlalchemy import select

from app.models.file import File
from app.models.gacha import GachaPrize, GachaRoll
from app.models.project import Project


def _doc():
    return {
        "format": "gacha3-local", "version": 1, "with_text_prizes": True,
        "project": {"name": "端末から"},
        "tags": [{"local_id": "t1", "name": "SSR", "color": "#f59e0b", "probability": None, "sort_order": 3}],
        "listeners": [{"local_id": "l1", "name": "みるく"}],
        "gachas": [
            {"local_id": "g1", "name": "本命", "draw_mode": "repeatable", "probability_mode": "weight",
             "pity_enabled": False, "pity_count": None, "activate": True,
             "pity_rules": [{"type": "every_n", "every_n": 2, "quantity": 1, "reward": "choice"}],
             "prizes": [
                 {"local_id": "p1", "name": "ボイス", "tag_local_id": "t1", "weight": 100, "is_lose": False, "stock_quantity": 5},
                 {"local_id": "p0", "name": "幻", "weight": 0, "is_lose": False},
             ]},
            {"local_id": "g2", "name": "準備中", "draw_mode": "repeatable", "probability_mode": "weight",
             "pity_enabled": False, "activate": True, "prizes": []},
        ],
        # 端末は新しい順に持っている
        "draws": [
            {"local_id": "d2", "gacha_local_id": "g1", "listener_local_id": "l1", "kind": "count", "at": "2026-11-20T13:10:00+09:00",
             "results": [{"prize_local_id": "p1"}, {"prize_local_id": None, "is_pity": True}]},
            {"local_id": "d1", "gacha_local_id": "g1", "listener_local_id": "l1", "kind": "count", "at": "2026-11-20T13:00:00+09:00",
             "results": [{"prize_local_id": "p1"}, {"prize_local_id": "p1"}]},
        ],
    }


async def test_import_keeps_stock_choice_order_empty_and_zero_weight(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    r = await client.post("/api/projects/import/local", json=_doc(), headers=h)
    assert r.status_code == 201, r.text
    m = r.json()
    pid, sid = m["project_id"], m["id_mappings"]["gachas"]["g1"]
    # 6: 景品 0 個のガチャも下書きで残る
    assert "g2" in m["id_mappings"]["gachas"]
    g2 = (await client.get(f"/api/projects/{pid}/gacha-sets/{m['id_mappings']['gachas']['g2']}", headers=h)).json()
    assert g2["status"] == "draft" and g2["prizes"] == []
    # 1: 在庫は上限 5 から配った 3 を引いた残り 2
    fid = (await db_session.scalar(select(GachaPrize).where(GachaPrize.id == m["id_mappings"]["prizes"]["p1"]))).file_id
    f = await db_session.get(File, fid)
    await db_session.refresh(f)
    assert f.stock_quantity == 2
    # 7: 重み 0 は 0 のまま
    p0 = await db_session.scalar(select(GachaPrize).where(GachaPrize.id == m["id_mappings"]["prizes"]["p0"]))
    assert p0.weight == 0
    # 3: 交換の権利が交換待ちとして移る
    grants = (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}/pity-grants?status=pending", headers=h)).json()
    assert grants["total"] == 1
    # 5: 番号は古い順（d1 が 1・2、d2 が 3）
    rolls = (await db_session.scalars(select(GachaRoll).where(GachaRoll.gacha_set_id == sid).order_by(GachaRoll.roll_number))).all()
    assert [x.roll_number for x in rolls] == [1, 2, 3]
    assert rolls[0].rolled_at < rolls[2].rolled_at
    # 公開の既定は OFF
    p = await db_session.get(Project, pid)
    await db_session.refresh(p)
    assert p.allow_search is False and p.is_public is False


async def test_zero_weight_never_in_normal_draw(client, test_user_token, test_project, test_target):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "z", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()["id"]
    base = f"/api/projects/{pid}/gacha-sets/{sid}"
    assert (await client.post(f"{base}/prizes", json={"name": "ふつう", "weight": 1, "is_lose": True}, headers=h)).status_code in (200, 201)
    r = await client.post(f"{base}/prizes", json={"name": "幻", "weight": 0, "is_lose": True}, headers=h)
    assert r.status_code in (200, 201), r.text
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    res = (await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 200}, headers=h)).json()
    assert {x["prize_name"] for x in res["results"]} == {"ふつう"}


async def test_new_project_is_not_public_by_default(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    p = (await client.post("/api/projects", json={"name": "ひみつ"}, headers=h)).json()
    assert p["allow_search"] is False and p["is_public"] is False
    p2 = (await client.patch(f"/api/projects/{p['id']}", json={"allow_search": True}, headers=h)).json()
    assert p2["allow_search"] is True  # 設定で出せるのは残す
