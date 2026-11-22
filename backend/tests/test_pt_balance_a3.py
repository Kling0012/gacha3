"""pt の残高（A-3、利用者 2026-11-22 21:36・21:39）: 残高・まとめて登録・消費の上限・回した分の消費・取り消しで戻る・履歴の内訳。"""
from app.services.pt_balance import parse_line
from tests.test_p0_integration import _setup


def test_parse_line():
    assert parse_line("ゆき 300") == ("ゆき", 300)
    assert parse_line("ゆき\t１，２００") == ("ゆき", 1200)  # タブ・全角の数字とカンマ
    assert parse_line("ミルク ちゃん　－５０") == ("ミルク ちゃん", -50)  # 名前の中の空白・全角の符号
    assert parse_line("そら −30pt") == ("そら", -30)
    assert parse_line("そら 30 pt") == ("そら", 30)
    assert parse_line("そら") is None and parse_line("そら 0") is None and parse_line("そら ,") is None
    assert parse_line("300") is None


async def _person(client, h, name):
    return (await client.post("/api/listeners", json={"name": name}, headers=h)).json()["id"]


async def _bal(client, h, lid):
    return (await client.get(f"/api/listeners/{lid}", headers=h)).json()["pt_balance"]


async def test_consume_stops_at_zero(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    lid = await _person(client, h, "ゆき")
    base = f"/api/listeners/{lid}/pt-entries"
    await client.post(base, json={"pt": 300}, headers=h)
    r = (await client.post(base, json={"pt": -500, "memo": "リクエスト"}, headers=h)).json()
    assert r["pt"] == -300 and r["short"] == 200
    assert await _bal(client, h, lid) == 0
    r = await client.post(base, json={"pt": -10}, headers=h)
    assert r.status_code == 200 and r.json()["id"] is None and r.json()["short"] == 10
    assert len((await client.get(base, headers=h)).json()["items"]) == 2
    # 消費の行の編集: その行を除いた残高まで
    eid = (await client.get(base, headers=h)).json()["items"][0]["id"]
    r = (await client.put(f"{base}/{eid}", json={"pt": -400}, headers=h)).json()
    assert r["pt"] == -300 and r["short"] == 100


async def test_bulk(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    a, b = await _person(client, h, "ミルク ちゃん"), await _person(client, h, "そら")
    await client.post(f"/api/listeners/{b}/pt-entries", json={"pt": 100}, headers=h)
    text = "ﾐﾙｸちゃん　１，０００\n\nそら -150\nだれか 50\nそら\n"
    r = (await client.post("/api/listeners/pt-bulk", json={"text": text, "memo": "11/22 配信"}, headers=h)).json()
    assert [(x["listener_id"], x["pt"]) for x in r["added"]] == [(a, 1000), (b, -100)]
    assert r["short"] == [{"listener_id": b, "name": "そら", "short": 50}]
    assert [(e["line"], e["reason"]) for e in r["errors"]] == [(4, "メンバーが見つかりません"), (5, "名前と pt が読めません")]
    assert await _bal(client, h, a) == 1000 and await _bal(client, h, b) == 0
    assert (await client.get(f"/api/listeners/{a}/pt-entries", headers=h)).json()["items"][0]["memo"] == "11/22 配信"
    names = [p["name"] for p in (await client.get("/api/listeners", headers=h)).json()["items"]]
    assert "だれか" not in names  # 自動で作らない


async def test_roll_consumes_and_void_restores(client, test_user_token, test_project):
    base, h, _ = await _setup(client, test_user_token, test_project.id, pt_per_roll=100, bundle=(11, 1000))
    pid = test_project.id
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "ゆき"}, headers=h)).json()
    lid = t["listener_id"]
    await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": 500}, headers=h)
    # 使わないときは消費しない
    r = (await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 1}, headers=h)).json()
    assert r["balance_used"] == 0 and await _bal(client, h, lid) == 500
    r = (await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 12, "use_balance": True}, headers=h)).json()
    assert r["pt_spent"] == 1100 and r["balance_used"] == 500 and r["balance_short"] == 600
    assert await _bal(client, h, lid) == 0
    e = next(x for x in (await client.get(f"/api/listeners/{lid}/pt-entries", headers=h)).json()["items"] if x["draw_id"])
    assert e["pt"] == -500 and e["draw_id"] == r["draw_id"] and e["memo"] == "通し 12連" and e["voided"] is False
    hist = (await client.get(f"/api/projects/{pid}/gacha-history", headers=h)).json()["items"]
    mine = [x for x in hist if x["draw_id"] == r["draw_id"]]
    assert len(mine) == 12 and all((x["draw_pt"], x["draw_rolls"], x["balance_used"]) == (1100, 12, 500) for x in mine)
    other = [x for x in hist if x["draw_id"] != r["draw_id"]]
    assert other[0]["draw_pt"] == 100 and other[0]["balance_used"] == 0
    # A-1 で取り消すと戻る・戻すとまた数える
    assert (await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/void", headers=h)).status_code == 200
    assert await _bal(client, h, lid) == 500
    assert [x["voided"] for x in (await client.get(f"/api/listeners/{lid}/pt-entries", headers=h)).json()["items"] if x["draw_id"]] == [True]
    assert (await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/restore", headers=h)).status_code == 200
    assert await _bal(client, h, lid) == 0


async def test_no_price_or_trial_does_not_consume(client, test_user_token, test_project):
    base, h, _ = await _setup(client, test_user_token, test_project.id, pt_per_roll=None, bundle=None)
    t = (await client.post(f"/api/projects/{test_project.id}/targets", json={"name": "そら"}, headers=h)).json()
    lid = t["listener_id"]
    await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": 500}, headers=h)
    r = (await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 3, "use_balance": True}, headers=h)).json()
    assert r["balance_used"] == 0
    r = (await client.post(f"{base}/roll", json={"target_id": t["id"], "pt": 3, "use_balance": True}, headers=h)).json()
    assert r["pt_spent"] == 3 and r["balance_used"] == 0  # 値段の無いガチャの pt で回す（1pt=1 連）
    r = await client.post(f"{base}/test-roll", json={"target_id": t["id"], "count": 3, "use_balance": True}, headers=h)
    assert r.status_code == 200
    assert await _bal(client, h, lid) == 500
