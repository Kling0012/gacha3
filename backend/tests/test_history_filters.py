"""履歴の絞り込み（D13）と、アーカイブした人の名前（#131）。"""


async def _setup(client, h):
    pid = (await client.post("/api/projects", json={"name": "履歴"}, headers=h)).json()["id"]
    ssr = (await client.post(f"/api/projects/{pid}/tags", json={"name": "SSR", "sort_order": 2}, headers=h)).json()["id"]
    sets = {}
    for name, mode in (("通常", "repeatable"), ("引切", "exhaustible_set")):
        sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": name, "draw_mode": mode, "probability_mode": "weight"}, headers=h)).json()["id"]
        fid = (await client.post(f"/api/projects/{pid}/files/text", json={"label": f"{name}の当たり", "content": "x"}, headers=h)).json()["id"]
        r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": f"{name}の当たり", "weight": 1, "tag_id": ssr, "file_id": fid}, headers=h)
        assert r.status_code in (200, 201), r.text
        await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/activate", headers=h)
        sets[name] = sid
    lose_sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "はずれ箱", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()["id"]
    await client.post(f"/api/projects/{pid}/gacha-sets/{lose_sid}/prizes", json={"name": "はずれ", "weight": 1, "is_lose": True}, headers=h)
    await client.post(f"/api/projects/{pid}/gacha-sets/{lose_sid}/activate", headers=h)
    sets["はずれ箱"] = lose_sid
    return pid, ssr, sets


async def test_history_filters(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, ssr, sets = await _setup(client, h)
    a = (await client.post(f"/api/projects/{pid}/targets", json={"name": "あおい"}, headers=h)).json()
    for sid, n in ((sets["通常"], 2), (sets["引切"], 1), (sets["はずれ箱"], 3)):
        r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": a["id"], "count": n}, headers=h)
        assert r.status_code == 200, r.text
    url = f"/api/projects/{pid}/gacha-history"
    get = lambda q: client.get(url + q, headers=h)  # noqa: E731
    assert (await get("")).json()["total"] == 6
    assert (await get(f"?gacha_set_ids={sets['通常']},{sets['引切']}")).json()["total"] == 3
    # レアリティはガチャごと（2026-11-27）: 各ガチャの SSR を渡すと全部、1 つのガチャの SSR だけならそのガチャの分だけ
    all_ssr = [t["id"] for t in (await client.get(f"/api/projects/{pid}/tags", headers=h)).json()["items"] if t["name"] == "SSR"]
    assert len(all_ssr) == 3 and ssr in all_ssr
    assert (await get(f"?tag_ids={','.join(map(str, all_ssr))}")).json()["total"] == 3
    assert (await get(f"?tag_ids={ssr}")).json()["total"] == 2
    assert (await get("?exclude_lose=true")).json()["total"] == 3
    assert (await get("?draw_mode=exhaustible_set")).json()["total"] == 1
    assert (await get("?q=通常の当")).json()["total"] == 2
    assert (await get("?date_from=2000-01-01T00:00:00Z&date_to=2000-01-02T00:00:00Z")).json()["total"] == 0


async def test_archived_listener_shows_original_name(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, _, sets = await _setup(client, h)
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "きのこ"}, headers=h)).json()
    await client.post(f"/api/projects/{pid}/gacha-sets/{sets['通常']}/roll", json={"target_id": t["id"], "count": 1}, headers=h)
    await client.delete(f"/api/projects/{pid}/targets/{t['id']}", headers=h)
    item = (await client.get(f"/api/projects/{pid}/gacha-history", headers=h)).json()["items"][0]
    assert item["target_name"] == "きのこ" and "_archived_" not in item["target_name"]
    assert item["target_archived"] is True
    # 元の名前でも探せる
    assert (await client.get(f"/api/projects/{pid}/gacha-history?target_name=きのこ", headers=h)).json()["total"] == 1
