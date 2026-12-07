"""#124 の 1・5・6: 天井の累計は「有料の 1 回」の数。確定枠で置き換えた有料の行も数え、コンプ・天井のおまけ・配ポスは数えない。
残り全部確定の「持っている物」はそのガチャで絞る。"""
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models.gacha import GachaDraw, GachaDrawItem, GachaPrize, GachaRoll, GachaSet
from app.services import roll_store


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


async def _gacha(client, h, pid, prizes, **kw):
    """prizes = [(名前, 重み)]。全部テキストのファイル付き。"""
    body = {"name": kw.pop("name", "G"), "draw_mode": "repeatable", "probability_mode": "weight"}
    body.update(kw)
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json=body, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    ids = {}
    for name, w, *fid in prizes:
        if fid:
            f_id = fid[0]
        else:
            f_id = (await client.post(f"/api/projects/{pid}/files/text", json={"label": name, "content": name}, headers=h)).json()["id"]
        r = await client.post(f"{base}/prizes", json={"name": name, "weight": w, "file_id": f_id}, headers=h)
        assert r.status_code in (200, 201), r.text
        ids[name] = r.json()["id"]
        ids["f" + name] = f_id
    return s["id"], base, ids


async def _activate(client, h, base, **patch):
    if patch:
        assert (await client.patch(base, json=patch, headers=h)).status_code == 200
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200


async def test_count_paid_by_kind_and_marks(db_session, test_project, test_target):
    """#124-6: kind が NULL の古い引きの行は有料として数え、コンプ・天井・配ポスの行は kind と印で外す。"""
    gs = GachaSet(project_id=test_project.id, name="g", draw_mode="repeatable", status="active")
    db_session.add(gs)
    await db_session.flush()
    p = GachaPrize(gacha_set_id=gs.id, name="a", weight=1)
    db_session.add(p)
    await db_session.flush()
    now = datetime.now(timezone.utc)
    tid = test_target.id

    def roll(n, draw_id=None, **flags):
        return GachaRoll(gacha_set_id=gs.id, target_id=tid, gacha_prize_id=p.id, roll_number=n, draw_id=draw_id,
                         is_pity=flags.get("pity", False), is_free_draw=flags.get("free", False), is_comp=flags.get("comp", False),
                         pt_spent=0, rolled_at=now)

    old = GachaDraw(gacha_set_id=gs.id, target_id=tid, kind=None, created_at=now)  # kind を入れる前の引き
    db_session.add(old)
    await db_session.flush()
    db_session.add_all([
        roll(1, old.id), roll(2, old.id),          # 有料: 2
        roll(3),                                    # 引きの無い古い行: 有料 1
        roll(4, old.id, comp=True),                 # コンプの行: 数えない
        roll(5, old.id, pity=True),                 # 天井のおまけ: 数えない
        roll(6, old.id, free=True),                 # 配ポス: 数えない
    ])

    async def compact(kind, **flags):
        d = GachaDraw(gacha_set_id=gs.id, target_id=tid, kind=kind, created_at=now)
        db_session.add(d)
        await db_session.flush()
        await roll_store.write_draw(db_session, gacha_set_id=gs.id, target_id=tid, draw=d, rolls=[dict(
            gacha_prize_id=p.id, roll_number=100 + d.id, is_pity=flags.get("pity", False), is_free_draw=flags.get("free", False),
            is_comp=flags.get("comp", False), is_swap=flags.get("swap", False), pt_spent=0)])

    await compact("normal")                      # 有料 1
    await compact("comp")                        # kind がコンプ: 数えない
    await compact("pity", pity=True)             # 交換・後回しの付与: 数えない
    await compact("pity")                        # 印が無くても kind=pity は数えない
    await compact("normal", pity=True)           # 天井のおまけ: 数えない
    await compact("normal", pity=True, swap=True)  # 確定枠で置き換えた有料の行: 数える
    await compact("normal", free=True)           # 配ポス: 数えない
    await db_session.commit()

    assert await roll_store.count_paid(db_session, gs.id, tid) == 2 + 1 + 1 + 1


async def _swap_gacha(client, h, pid):
    """確定枠（3 連で B を 1 個）。B は重み 0 なので、ふだんは出ず必ず置き換えになる。"""
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 0)], pt_per_roll=100)
    await _activate(client, h, base, pity_enabled=True, pity_rules=[
        {"type": "per_draw", "index": 0, "draw_count": 3, "minimum_count": 1, "prize_ids": [ids["B"]]}])
    return sid, base, ids


async def test_per_draw_swap_is_paid(client, db_session, test_user_token, test_project, test_target):
    """#124-5: 確定枠で中身を置き換えた有料の行は is_swap で書かれ、累計（count_paid）に入る。"""
    h = H(test_user_token)
    sid, base, ids = await _swap_gacha(client, h, test_project.id)
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 3}, headers=h)
    assert r.status_code == 200, r.text
    assert [x["prize_id"] for x in r.json()["results"]].count(ids["B"]) == 1
    items = (await db_session.scalars(select(GachaDrawItem).where(GachaDrawItem.gacha_set_id == sid))).all()
    assert [(i.gacha_prize_id, i.count) for i in items if i.is_swap] == [(ids["B"], 1)]
    assert await roll_store.count_paid(db_session, sid, test_target.id) == 3
    # 回す画面の累計も同じ数え方
    prog = (await client.get(f"/api/projects/{test_project.id}/gacha-sets/{sid}/progress?target_id={test_target.id}", headers=h)).json()
    assert prog["rolls"] == 3


async def test_swap_mark_survives_edit_and_export(client, db_session, test_user_token, test_project, test_target):
    """is_swap は履歴から直す（個数）と書き出し→読み込みで消えない。"""
    h = H(test_user_token)
    pid, tid = test_project.id, test_target.id
    sid, base, ids = await _swap_gacha(client, h, pid)
    r = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 3}, headers=h)).json()
    d = await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/adjust", json={"prize_id": ids["A"], "count": 3}, headers=h)
    assert d.status_code == 200, d.text
    db_session.expire_all()
    assert await roll_store.count_paid(db_session, sid, tid) == 4
    swaps = (await db_session.scalars(select(GachaDrawItem).where(GachaDrawItem.gacha_set_id == sid, GachaDrawItem.is_swap == True))).all()  # noqa: E712
    assert sum(i.count for i in swaps) == 1

    doc = (await client.get(f"/api/projects/{pid}/export?participants=true&records=true", headers=h)).json()
    imp = await client.post("/api/projects/import", json={"document": doc, "include_participants": True, "include_records": True}, headers=h)
    assert imp.status_code == 201, imp.text
    new_sid = (await client.get(f"/api/projects/{imp.json()['project_id']}/gacha-sets", headers=h)).json()["items"][0]["id"]
    items = (await db_session.scalars(select(GachaDrawItem).where(GachaDrawItem.gacha_set_id == new_sid))).all()
    assert sum(i.count for i in items if i.is_swap) == 1
    assert await roll_store.count_paid(db_session, new_sid, items[0].target_id) == 4


async def test_pity_all_owned_is_per_gacha(client, db_session, test_user_token, test_project, test_target):
    """#124-1: 同じファイルを別のガチャで当てていても、このガチャの残り全部確定ではそのファイルの景品を渡す。"""
    h = H(test_user_token)
    pid = test_project.id
    _, other, oids = await _gacha(client, h, pid, [("X", 1)], name="別")
    await _activate(client, h, other)
    r = await client.post(f"{other}/roll", json={"target_id": test_target.id, "count": 1}, headers=h)
    assert r.status_code == 200, r.text

    _, base, ids = await _gacha(client, h, pid, [("A", 1), ("X2", 0, oids["fX"])], name="本")
    await _activate(client, h, base, pity_enabled=True, pity_count=2)
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": test_target.id, "count": 2}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["is_pity"] is True
    assert [x["prize_id"] for x in body["results"] if x["is_pity"]] == [ids["X2"]]


async def test_exhaustible_over_request_without_reaching_pity_is_rejected(client, db_session, test_user_token, test_project, test_target):
    """引切: 引ける数では累計が n に届かないのに残りより多く頼んだら、今まで通り 400。pt を取って少なく渡さない。"""
    h = H(test_user_token)
    pid, tid = test_project.id, test_target.id
    # B は重み 0（残り全部確定でだけ出る）。1 人が有料で引けるのは 1 回なので pity_count=10 には届かない
    sid, base, ids = await _gacha(client, h, pid, [("A", 1), ("B", 0)], draw_mode="exhaustible_target", pt_per_roll=100)
    await _activate(client, h, base, pity_enabled=True, pity_count=10)
    r = await client.post(f"{base}/roll", json={"target_id": tid, "count": 10}, headers=h)
    assert r.status_code == 400, r.text
    assert await roll_store.count_paid(db_session, sid, tid) == 0

    # 引ける数でちょうど n に届くなら、残りより多く頼んでも残り全部確定が出る（今まで通り）
    sid, base, ids = await _gacha(client, h, pid, [("C", 1), ("D", 0)], name="G2", draw_mode="exhaustible_target")
    await _activate(client, h, base, pity_enabled=True, pity_count=1)
    r = await client.post(f"{base}/roll?detail=rolls", json={"target_id": tid, "count": 10}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["is_pity"] is True
    assert sorted(x["prize_id"] for x in r.json()["results"]) == sorted([ids["C"], ids["D"]])
