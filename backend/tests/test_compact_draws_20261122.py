"""1 回の引きを 1 行にまとめる（2026-11-22 利用者 14:37「引いた順番は残す」・20:15「新しい分だけ新しい形、古い記録はそのまま読める」）。

確かめること:
- 新しく引いた分は gacha_draws の 1 行（seq に引いた順）＋景品ごとの個数で、gacha_rolls には書かない。
- 同じ記録を古い形（1 連 1 行）に置き換えても、履歴・集計・受け取り・天井・引切・pt 合計・書き出しの答えが同じ。
- 古い形の記録の上に新しい形で引き足しても、番号・天井・引切の残りが続きになる。
- migration の down で新しい形の引きを 1 連 1 行に戻しても、失わない。
"""
import pytest
from sqlalchemy import delete, func, select

from app.models.gacha import GachaDraw, GachaDrawItem, GachaRoll
from app.services import roll_store


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    # 比べるために受け取りの口を何十回も叩くので、回数制限は外す（制限そのものは別の試験）
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)
    monkeypatch.setattr(rl, "_is_rate_limited_memory", lambda *a, **k: False)


async def _set(client, h, pid, name, **kw):
    body = {"name": name, "draw_mode": kw.pop("draw_mode", "repeatable"), "probability_mode": "weight"}
    body.update(kw)
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json=body, headers=h)).json()
    return s["id"], f"/api/projects/{pid}/gacha-sets/{s['id']}"


async def _prize(client, h, pid, base, name, weight, lose=False):
    body = {"name": name, "weight": weight}
    if lose:
        body.update(is_lose=True, lose_message="また")
    else:
        f = (await client.post(f"/api/projects/{pid}/files/text", json={"label": name, "content": name}, headers=h)).json()
        body["file_id"] = f["id"]
    r = await client.post(f"{base}/prizes", json=body, headers=h)
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


async def to_legacy(db):
    """新しい形の引きを全部、古い形（1 連 1 行）に置き換える。migration の down と同じ広げ方。"""
    draws = (await db.scalars(select(GachaDraw).where(GachaDraw.seq.isnot(None)))).all()
    for d in draws:
        for r in roll_store.expand(d):
            db.add(GachaRoll(gacha_set_id=r.gacha_set_id, target_id=r.target_id, gacha_prize_id=r.gacha_prize_id,
                             roll_number=r.roll_number, is_pity=r.is_pity, is_free_draw=r.is_free_draw, is_comp=r.is_comp,
                             pt_spent=r.pt_spent, draw_id=d.id, rolled_at=d.created_at))
        d.seq = None
        d.first_roll = d.roll_count = d.pt_total = None
    await db.execute(delete(GachaDrawItem))
    await db.commit()
    db.expire_all()


def _strip(x):
    """比べる前に、形で変わる値（1 連の id）と並びが決まっていない所を落とす。"""
    if isinstance(x, dict):
        return {k: _strip(v) for k, v in x.items() if k not in ("id", "draw_id", "generated_at", "exported_at")}
    if isinstance(x, list):
        return [_strip(v) for v in x]
    return x


async def _snapshot(client, h, pid, tids, sids):
    out = {}
    for tid in tids:
        t = (await client.get(f"/api/projects/{pid}/targets", headers=h)).json()
        tok = next(i for i in t["items"] if i["id"] == tid)["dl_token"]
        hist = (await client.get(f"/api/download/{tok}/gacha-history")).json()
        out[f"dlhist{tid}"] = hist
        for sid in sids:
            for kind in ("all", "win", "lose", "pity"):
                out[f"rolls{tid}-{sid}-{kind}"] = (await client.get(
                    f"/api/download/{tok}/gacha-history/rolls?gacha_set_id={sid}&kind={kind}&offset=3&limit=7")).json()
            out[f"sum{tid}-{sid}"] = (await client.get(f"/api/projects/{pid}/targets/{tid}/gacha-summary?gacha_set_id={sid}", headers=h)).json()
            out[f"state{tid}-{sid}"] = (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}/progress?target_id={tid}", headers=h)).json()
        dl = (await client.get(f"/api/dl/{tok}")).json()
        for k in ("files", "text_entries"):
            dl[k] = sorted(dl.get(k) or [], key=lambda e: (e.get("gacha_set_id") or 0, e.get("tag_id") or 0, e.get("original_name") or ""))
        out[f"dl{tid}"] = dl
    for page in (1, 2, 3):
        out[f"hist{page}"] = (await client.get(f"/api/projects/{pid}/gacha-history?page={page}&page_size=9", headers=h)).json()
    out["hist-nolose"] = (await client.get(f"/api/projects/{pid}/gacha-history?exclude_lose=true&page_size=200", headers=h)).json()
    out["hist-set"] = (await client.get(f"/api/projects/{pid}/gacha-history?gacha_set_ids={sids[0]}&page_size=200", headers=h)).json()
    for k in [k for k in out if k.startswith("hist")]:  # その回の pt と内訳（A-3）は新しい形の時だけ出る
        for it in out[k]["items"]:
            for x in ("draw_pt", "draw_rolls", "balance_used"):
                it.pop(x, None)
    out["sets"] = (await client.get(f"/api/projects/{pid}/gacha-history/gacha-sets", headers=h)).json()
    out["targets"] = (await client.get(f"/api/projects/{pid}/gacha-history/targets", headers=h)).json()
    d = (await client.get(f"/api/projects/{pid}/dashboard", headers=h)).json()
    out["dash"] = d
    out["listeners"] = sorted([(l["name"], l.get("total_pt_spent")) for l in (await client.get("/api/listeners", headers=h)).json()["items"]])
    for sid in sids:
        g = (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}", headers=h)).json()
        out[f"set{sid}"] = {k: g.get(k) for k in ("roll_count", "has_rolls", "can_edit")}
    ex = (await client.get(f"/api/projects/{pid}/export?include_records=true", headers=h))
    if ex.status_code == 200:
        rec = (ex.json().get("records") or {})
        out["export_rolls"] = sorted((r["gacha_id"], r["participant_id"], r["roll_number"], r["prize_id"], r["is_pity"], r["is_free_draw"], r["is_comp"], r["pt_spent"]) for r in rec.get("rolls", []))
    return _strip(out)


async def _scenario(client, h, pid, tid, tid2):
    s1, b1 = await _set(client, h, pid, "ふつう", pt_per_roll=100, completion_pt=5000)
    a = await _prize(client, h, pid, b1, "A", 2)
    await _prize(client, h, pid, b1, "B", 3)
    c = await _prize(client, h, pid, b1, "C", 1)
    await _prize(client, h, pid, b1, "ハズレ", 6, lose=True)
    rules = [{"type": "every_n", "index": 0, "every_n": 5, "prize_ids": [a]},
             {"type": "per_draw", "index": 1, "draw_count": 10, "minimum_count": 1, "prize_ids": [c]},
             {"type": "total_pt", "index": 2, "n": 1500, "reward": "choice"}]
    r = await client.patch(b1, json={"pity_enabled": True, "pity_rules": rules}, headers=h)
    assert r.status_code == 200, r.text
    assert (await client.post(f"{b1}/activate", headers=h)).status_code == 200
    s2, b2 = await _set(client, h, pid, "引切", draw_mode="exhaustible_target")
    for n in "XYZW":
        await _prize(client, h, pid, b2, n, 1)
    assert (await client.post(f"{b2}/activate", headers=h)).status_code == 200
    for body in ({"target_id": tid, "count": 7}, {"target_id": tid, "count": 11}, {"target_id": tid2, "count": 3},
                 {"target_id": tid, "pt": 1000}):
        r = await client.post(f"{b1}/roll", json=body, headers=h)
        assert r.status_code == 200, r.text
    r = await client.post(f"{b1}/roll", json={"target_id": tid2, "comp": True}, headers=h)
    assert r.status_code == 200, r.text
    for who, n in ((tid, 2), (tid2, 1), (tid, 1)):
        r = await client.post(f"{b2}/roll", json={"target_id": who, "count": n}, headers=h)
        assert r.status_code == 200, r.text
    return [s1, s2]


async def test_new_rolls_are_one_row_per_draw(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = {"Authorization": f"Bearer {test_user_token}"}
    await _scenario(client, h, test_project.id, test_target.id, test_target2.id)
    assert await db_session.scalar(select(func.count(GachaRoll.id))) == 0
    draws = (await db_session.scalars(select(GachaDraw))).all()
    assert draws and all(d.seq is not None for d in draws)
    for d in draws:
        n = await db_session.scalar(select(func.sum(GachaDrawItem.count)).where(GachaDrawItem.draw_id == d.id))
        assert n == d.roll_count == len(d.seq["i"])
        # 引いた順は seq に残る、番号は first_roll から続き
        assert [r.roll_number for r in roll_store.expand(d)] == list(range(d.first_roll, d.first_roll + d.roll_count))
    # 行の数は景品の種類の数まで（1 万連でも 1 万行にならない）
    assert await db_session.scalar(select(func.count(GachaDrawItem.id))) < sum(d.roll_count for d in draws)


async def test_same_answers_in_old_and_new_form(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, tids = test_project.id, [test_target.id, test_target2.id]
    sids = await _scenario(client, h, pid, *tids)
    new = await _snapshot(client, h, pid, tids, sids)
    # 確定枠で置き換えた有料の行（is_swap）は古い形に印が無いので、天井の累計から外れる（#124-5、古い記録は今までどおり）
    swaps = dict(((s, t), int(n)) for s, t, n in (await db_session.execute(
        select(GachaDrawItem.gacha_set_id, GachaDrawItem.target_id, func.sum(GachaDrawItem.count))
        .where(GachaDrawItem.is_swap == True).group_by(GachaDrawItem.gacha_set_id, GachaDrawItem.target_id))).all())  # noqa: E712
    assert swaps  # 筋書きの確定枠で置き換えが起きている
    await to_legacy(db_session)
    assert await db_session.scalar(select(func.count(GachaDrawItem.id))) == 0
    old = await _snapshot(client, h, pid, tids, sids)
    for tid in tids:
        for sid in sids:
            old[f"state{tid}-{sid}"]["rolls"] += swaps.get((sid, tid), 0)
    for k in new:
        assert new[k] == old[k], k
    assert new["dash"]["rolls_total"] > 0 and new["dash"]["pt_total"] > 0


async def test_new_rolls_continue_after_old_records(client, db_session, test_user_token, test_project, test_target, test_target2):
    """古い形の記録（本番に今ある物）の上に新しい形で引き足す: 番号・天井・引切・pt が続きになる。"""
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, tid, tid2 = test_project.id, test_target.id, test_target2.id
    sids = await _scenario(client, h, pid, tid, tid2)
    await to_legacy(db_session)
    before = (await client.get(f"/api/projects/{pid}/gacha-sets/{sids[0]}/progress?target_id={tid}", headers=h)).json()
    r = (await client.post(f"/api/projects/{pid}/gacha-sets/{sids[0]}/roll?detail=rolls", json={"target_id": tid, "count": 4}, headers=h)).json()
    old_max = await db_session.scalar(select(func.max(GachaRoll.roll_number)).where(GachaRoll.gacha_set_id == sids[0], GachaRoll.target_id == tid))
    assert [x["roll_number"] for x in r["results"]][:4] == list(range(old_max + 1, old_max + 5))
    after = (await client.get(f"/api/projects/{pid}/gacha-sets/{sids[0]}/progress?target_id={tid}", headers=h)).json()
    assert after["rolls"] == before["rolls"] + 4
    assert after["pt_spent"] == before["pt_spent"] + 400
    # 引切: 古い形で 3 個出た人は残り 1、新しい形で 1 個引くと 0、もう引けない
    st = (await client.get(f"/api/projects/{pid}/gacha-sets/{sids[1]}/progress?target_id={tid}", headers=h)).json()
    assert st["remaining"] == 1
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{sids[1]}/roll", json={"target_id": tid, "count": 1}, headers=h)).status_code == 200
    st = (await client.get(f"/api/projects/{pid}/gacha-sets/{sids[1]}/progress?target_id={tid}", headers=h)).json()
    assert st["remaining"] == 0
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{sids[1]}/roll", json={"target_id": tid, "count": 1}, headers=h)).status_code == 400
    # 両方の形が混ざった履歴も、何連目かの順に途切れなく並ぶ
    tok = (await client.get(f"/api/projects/{pid}/targets", headers=h)).json()["items"]
    tok = next(i for i in tok if i["id"] == tid)["dl_token"]
    got, off = [], 0
    while off is not None:
        p = (await client.get(f"/api/download/{tok}/gacha-history/rolls?gacha_set_id={sids[0]}&offset={off}&limit=6")).json()
        got += p["rolls"]
        off = p["next_offset"]
    nums = [x["roll_number"] for x in got]
    assert nums == sorted(nums) and nums == list(range(1, old_max + r["total_rolls"] + 1))


async def test_migration_down_keeps_new_draws(client, db_session, test_user_token, test_project, test_target, test_target2):
    """down の広げ方（to_legacy と同じ）で、新しい形の引きの連数・pt が 1 連 1 行に全部残る。"""
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, tid, tid2 = test_project.id, test_target.id, test_target2.id
    await _scenario(client, h, pid, tid, tid2)
    n_new = await db_session.scalar(select(func.sum(GachaDrawItem.count)))
    pt_new = await db_session.scalar(select(func.sum(GachaDrawItem.pt_spent)))
    await to_legacy(db_session)
    assert await db_session.scalar(select(func.count(GachaRoll.id))) == n_new
    assert await db_session.scalar(select(func.sum(GachaRoll.pt_spent))) == pt_new
