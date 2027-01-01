"""#608: 取り消した回の「pt の自動の消費」の行は pt を変えられない（400）。メモだけ直すと、使った pt はそのまま。"""
from tests.test_p0_integration import _setup


async def _bal(client, h, lid):
    return (await client.get(f"/api/listeners/{lid}", headers=h)).json()["pt_balance"]


async def _voided_auto_entry(client, token, pid):
    """1 回 100 pt。ゆきに 500 pt → 残高で 3 回（300 pt の自動の消費）→ 取り消し → 手で 400 pt の消費（残高 100）。"""
    base, h, _ = await _setup(client, token, pid, pt_per_roll=100, bundle=None)
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "ゆき"}, headers=h)).json()
    lid = t["listener_id"]
    ents = f"/api/listeners/{lid}/pt-entries"
    await client.post(ents, json={"pt": 500}, headers=h)
    r = (await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 3, "use_balance": True}, headers=h)).json()
    assert r["balance_used"] == 300
    draw_id = r["draw_id"]
    assert (await client.post(f"/api/projects/{pid}/draws/d{draw_id}/void", headers=h)).status_code == 200
    await client.post(ents, json={"pt": -400}, headers=h)
    assert await _bal(client, h, lid) == 100
    e = next(x for x in (await client.get(ents, headers=h)).json()["items"] if x["draw_id"])
    assert (e["pt"], e["voided"]) == (-300, True)
    return h, lid, ents, e, draw_id


async def test_memo_only_edit_keeps_pt(client, test_user_token, test_project):
    pid = test_project.id
    h, lid, ents, e, draw_id = await _voided_auto_entry(client, test_user_token, pid)
    r = await client.put(f"{ents}/{e['id']}", json={"pt": -300, "memo": "直したメモ", "occurred_at": e["occurred_at"]}, headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert (body["pt"], body["short"], body["memo"], body["voided"]) == (-300, 0, "直したメモ", True)
    assert await _bal(client, h, lid) == 100
    # 戻すと 300 pt 分を数える
    assert (await client.post(f"/api/projects/{pid}/draws/d{draw_id}/restore", headers=h)).status_code == 200
    e2 = next(x for x in (await client.get(ents, headers=h)).json()["items"] if x["draw_id"])
    assert (e2["pt"], e2["voided"]) == (-300, False)


async def test_memo_only_edit_with_zero_balance(client, test_user_token, test_project):
    pid = test_project.id
    h, lid, ents, e, _ = await _voided_auto_entry(client, test_user_token, pid)
    await client.post(ents, json={"pt": -100}, headers=h)
    assert await _bal(client, h, lid) == 0
    r = await client.put(f"{ents}/{e['id']}", json={"pt": -300, "memo": "メモ"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["pt"] == -300


async def test_pt_change_refused(client, test_user_token, test_project):
    pid = test_project.id
    h, lid, ents, e, _ = await _voided_auto_entry(client, test_user_token, pid)
    r = await client.put(f"{ents}/{e['id']}", json={"pt": -200, "memo": "メモ"}, headers=h)
    assert r.status_code == 400, r.text
    assert "pt" in r.json()["detail"]
    e2 = next(x for x in (await client.get(ents, headers=h)).json()["items"] if x["draw_id"])
    assert (e2["pt"], e2["memo"]) == (-300, e["memo"])
