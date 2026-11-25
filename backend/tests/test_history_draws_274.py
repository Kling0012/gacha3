"""#274: 履歴を 1 回の引き 1 行に。GET /api/projects/{pid}/gacha-history/draws は引きごとに 1 行（日時・メンバー・ガチャ・連数・pt）と
景品ごとの個数を返す。1 連ずつは今の /gacha-history に draw_key を付けて同じ並び・同じ件数。古い形と新しい形が混ざっても同じ見え方。"""
from datetime import datetime, timedelta, timezone

import pytest

from app.models.gacha import GachaRoll
from tests.test_draw_edit_a1 import _setup


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _draws(client, h, pid, **q):
    qs = "&".join(f"{k}={v}" for k, v in q.items())
    r = await client.get(f"/api/projects/{pid}/gacha-history/draws?page_size=50&{qs}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


async def _rolls(client, h, pid, **q):
    out, page = [], 1
    while True:
        qs = "&".join(f"{k}={v}" for k, v in {**q, "page": page}.items())
        r = (await client.get(f"/api/projects/{pid}/gacha-history?page_size=200&{qs}", headers=h)).json()
        out += r["items"]
        if page >= r["pages"]:
            return r["total"], out
        page += 1


async def test_one_row_per_draw_and_rolls_inside(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, t1, t2 = test_project.id, test_target.id, test_target2.id
    sid, base, ids = await _setup(client, h, pid)
    r20 = (await client.post(f"{base}/roll", json={"target_id": t1, "count": 20}, headers=h)).json()
    r10k = (await client.post(f"{base}/roll", json={"target_id": t2, "count": 10000}, headers=h)).json()
    # 古い形（1 連 1 行、引きの無い物）を 3 連分。同じ時刻の行は 1 回の引き
    old = datetime.now(timezone.utc) - timedelta(days=1)
    db_session.add_all([GachaRoll(gacha_set_id=sid, target_id=t1, gacha_prize_id=ids[k], roll_number=900 + n, pt_spent=100, rolled_at=old)
                        for n, k in enumerate(("A", "B", "A"))])
    await db_session.commit()

    d = await _draws(client, h, pid)
    assert d["total"] == 3 and len(d["items"]) == 3
    by = {x["key"]: x for x in d["items"]}
    a, b = by[f"d{r20['draw_id']}"], by[f"d{r10k['draw_id']}"]
    assert a["rolls"] == 20 and sum(i["count"] for i in a["items"]) == 20 and a["pt"] == 2000
    assert b["rolls"] == 10000 and sum(i["count"] for i in b["items"]) == 10000
    assert a["draw_ref"] == a["key"] and a["target_id"] == t1 and a["gacha_set_name"]
    legacy = next(x for x in d["items"] if x["key"].startswith("r"))
    assert legacy["rolls"] == 3 and {i["prize_id"]: i["count"] for i in legacy["items"]} == {ids["A"]: 2, ids["B"]: 1}
    assert legacy["pt"] == 300
    # 新しい順
    assert d["items"][-1]["key"] == legacy["key"]

    # 1 連ずつ（今の表）: 同じ件数・同じ並び
    for x in d["items"]:
        total, rows = await _rolls(client, h, pid, draw_key=x["key"])
        assert total == x["rolls"] == len(rows)
        cnt = {}
        for r in rows:
            cnt[r["prize_id"]] = cnt.get(r["prize_id"], 0) + 1
        assert cnt == {i["prize_id"]: i["count"] for i in x["items"]}
    _, rows20 = await _rolls(client, h, pid, draw_key=a["key"])
    _, all_rows = await _rolls(client, h, pid, target_id=t1)
    assert [r["id"] for r in rows20] == [r["id"] for r in all_rows if r["draw_id"] == r20["draw_id"]]


async def test_filters_keep_counts(client, db_session, test_user_token, test_project, test_target, test_target2):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, t1, t2 = test_project.id, test_target.id, test_target2.id
    sid, base, ids = await _setup(client, h, pid)
    lose = (await client.post(f"{base}/prizes", json={"name": "ハズレ", "weight": 3, "is_lose": True}, headers=h)).json()["id"]
    for t, n in ((t1, 30), (t2, 50), (t1, 7)):
        await client.post(f"{base}/roll", json={"target_id": t, "count": n}, headers=h)
    old = datetime.now(timezone.utc) - timedelta(hours=3)  # 古い形は 1 回の引きの行が同じ時刻
    db_session.add_all([GachaRoll(gacha_set_id=sid, target_id=t2, gacha_prize_id=p, roll_number=500 + k, rolled_at=old)
                        for k, p in enumerate((ids["C"], lose, ids["C"]))])
    await db_session.commit()
    name2 = test_target2.name
    for q in ({}, {"exclude_lose": "true"}, {"target_name": name2}, {"q": "A"}, {"draw_mode": "repeatable"},
              {"date_from": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat().replace("+00:00", "Z")}):
        d = await _draws(client, h, pid, **q)
        total, _ = await _rolls(client, h, pid, **q)
        assert sum(x["rolls"] for x in d["items"]) == total, q
        for x in d["items"]:
            assert sum(i["count"] for i in x["items"]) == x["rolls"], q
    assert all(not i["is_lose"] for x in (await _draws(client, h, pid, exclude_lose="true"))["items"] for i in x["items"])
    # 取り消した回は include_voided の時だけ印つきで出る
    d = await _draws(client, h, pid)
    key = next(x["key"] for x in d["items"] if x["key"].startswith("d"))
    await client.post(f"/api/projects/{pid}/draws/{key}/void", headers=h)
    assert key not in {x["key"] for x in (await _draws(client, h, pid))["items"]}
    v = {x["key"]: x for x in (await _draws(client, h, pid, include_voided="true"))["items"]}
    assert v[key]["voided"] is True
    # ページ分け
    p1 = await client.get(f"/api/projects/{pid}/gacha-history/draws?page_size=1&page=2", headers=h)
    assert p1.json()["pages"] == 3 and len(p1.json()["items"]) == 1
