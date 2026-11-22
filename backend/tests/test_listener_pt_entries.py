"""メンバーごとの pt の記録（2026-11-22 利用者「日付 時間 PT 数 メモ」）。持ち主だけが一覧・追加・編集・削除できる。"""


async def _person(client, h, name="ゆき"):
    return (await client.post("/api/listeners", json={"name": name}, headers=h)).json()["id"]


async def test_add_list_edit_delete_newest_first(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    lid = await _person(client, h)
    base = f"/api/listeners/{lid}/pt-entries"
    a = await client.post(base, json={"pt": 300, "memo": " 投げ銭 ", "occurred_at": "2026-11-20T21:00:00+09:00"}, headers=h)
    assert a.status_code == 201 and a.json()["memo"] == "投げ銭"
    b = (await client.post(base, json={"pt": -50}, headers=h)).json()  # 日時の既定は今・負は取り消し
    items = (await client.get(base, headers=h)).json()["items"]
    assert [x["id"] for x in items] == [b["id"], a.json()["id"]]
    d = (await client.get(f"/api/listeners/{lid}", headers=h)).json()
    assert d["total_pt_registered"] == 250 and d["total_pt_spent"] == 0  # 引いた分とは別
    r = await client.put(f"{base}/{b['id']}", json={"pt": 20, "memo": ""}, headers=h)
    assert r.status_code == 200 and r.json()["pt"] == 20 and r.json()["memo"] is None
    assert (await client.delete(f"{base}/{a.json()['id']}", headers=h)).status_code == 204
    assert (await client.get(f"/api/listeners/{lid}", headers=h)).json()["total_pt_registered"] == 20


async def test_rejects_zero_and_long_memo(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    base = f"/api/listeners/{await _person(client, h)}/pt-entries"
    assert (await client.post(base, json={"pt": 0}, headers=h)).status_code == 422
    assert (await client.post(base, json={"pt": 1, "memo": "あ" * 201}, headers=h)).status_code == 422
    assert (await client.post(base, json={"pt": 1.5}, headers=h)).status_code == 422


async def test_only_owner(client, test_user_token, test_other_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    o = {"Authorization": f"Bearer {test_other_user_token}"}
    lid = await _person(client, h)
    e = (await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": 10}, headers=h)).json()
    assert (await client.get(f"/api/listeners/{lid}/pt-entries", headers=o)).status_code == 404
    assert (await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": 1}, headers=o)).status_code == 404
    assert (await client.put(f"/api/listeners/{lid}/pt-entries/{e['id']}", json={"pt": 1}, headers=o)).status_code == 404
    assert (await client.delete(f"/api/listeners/{lid}/pt-entries/{e['id']}", headers=o)).status_code == 404
    # 別のメンバーの id を付けても触れない
    other_lid = await _person(client, h, "そら")
    assert (await client.delete(f"/api/listeners/{other_lid}/pt-entries/{e['id']}", headers=h)).status_code == 404


async def test_merge_moves_entries(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    a, b = await _person(client, h, "あお"), await _person(client, h, "あおい")
    await client.post(f"/api/listeners/{b}/pt-entries", json={"pt": 70}, headers=h)
    assert (await client.post(f"/api/listeners/{a}/merge", json={"other_id": b}, headers=h)).status_code == 200
    assert (await client.get(f"/api/listeners/{a}", headers=h)).json()["total_pt_registered"] == 70
