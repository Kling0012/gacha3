"""端末で引いた結果から受け取りリンク（#107）。"""

GOOD = "dev-abcdefgh1234"


def _draw(lid, names, pt=0, at="2026-11-21T10:00:00+09:00"):
    return {"local_id": lid, "at": at, "kind": "pt" if pt else "count", "pt_spent": pt,
            "results": [{"name": n, "is_lose": n == "ハズレ", "is_pity": n.endswith("!"), "tag": None if n == "ハズレ" else {"name": "SSR" if "ボイス" in n else "N", "color": "#d97706", "sort_order": 3 if "ボイス" in n else 0}} for n in names]}


async def test_publish_is_idempotent_and_appends(client, test_user_token, test_other_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    body = {"device_key": GOOD, "gacha_name": "デジタル", "listener_name": "みるく", "draws": [_draw("d1", ["スタンプ", "ボイス", "ハズレ"], 300)]}
    r1 = (await client.post("/api/local-links", json=body, headers=h)).json()
    assert r1["added"] == 1 and r1["dl_url"].startswith("/dl/")
    r2 = (await client.post("/api/local-links", json=body, headers=h)).json()
    assert r2["added"] == 0 and r2["dl_url"] == r1["dl_url"] and r2["project_id"] == r1["project_id"]
    body["draws"].append(_draw("d2", ["スタンプ"], at="2026-11-21T10:05:00+09:00"))
    r3 = (await client.post("/api/local-links", json=body, headers=h)).json()
    assert r3["added"] == 1 and r3["dl_url"] == r1["dl_url"]
    tok = r1["dl_url"].split("/dl/")[1]
    page = (await client.get(f"/api/dl/{tok}")).json()
    rows = page["files"] + page["text_entries"]
    assert sorted({x["original_name"] for x in rows}) == ["スタンプ", "ボイス"]
    assert {x["original_name"]: (x["tag_name"], x.get("tag_color")) for x in rows}["ボイス"] == ("SSR", "#d97706")
    hist = (await client.get(f"/api/projects/{r1['project_id']}/gacha-history", headers=h)).json()
    assert hist["total"] == 4
    # 別のリスナーは別のリンク、同じプロジェクト
    r4 = (await client.post("/api/local-links", json={**body, "listener_name": "あお", "draws": [_draw("d9", ["スタンプ"])]}, headers=h)).json()
    assert r4["project_id"] == r1["project_id"] and r4["dl_url"] != r1["dl_url"]
    # 別の人の同じ端末キーは別のプロジェクト
    o = (await client.post("/api/local-links", json=body, headers={"Authorization": f"Bearer {test_other_user_token}"})).json()
    assert o["project_id"] != r1["project_id"]


async def test_requires_login_and_valid_key(client, test_user_token):
    body = {"device_key": GOOD, "gacha_name": "g", "listener_name": "l", "draws": []}
    assert (await client.post("/api/local-links", json=body)).status_code == 401
    bad = {**body, "device_key": "../x"}
    assert (await client.post("/api/local-links", json=bad, headers={"Authorization": f"Bearer {test_user_token}"})).status_code == 422
