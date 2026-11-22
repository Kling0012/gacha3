"""#123-4: 端末で出した受け取りリンクは、取り込んだ後も同じリンクで、取り込んだリスナーの景品を見せる。"""

DEV = "devkey12345678"


def _doc(**kw):
    doc = {
        "format": "gacha3-local", "version": 1,
        "project": {"name": "取り込み"},
        "tags": [],
        "listeners": [{"local_id": "l1", "name": "そら"}],
        "gachas": [{"local_id": "g1", "name": "夏ガチャ", "draw_mode": "repeatable", "probability_mode": "weight", "activate": True, "pity_enabled": False,
                    "prizes": [{"local_id": "p1", "name": "しおり", "weight": 1, "is_lose": False}]}],
        "draws": [{"local_id": "d1", "gacha_local_id": "g1", "listener_local_id": "l1", "kind": "count", "pt_spent": 0,
                   "results": [{"prize_local_id": "p1", "is_pity": False}]}],
        "with_text_prizes": True,
    }
    doc.update(kw)
    return doc


async def test_device_link_moves_to_imported_listener(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    # 配信中に端末から出したリンク
    r = await client.post("/api/local-links", json={"device_key": DEV, "gacha_name": "夏ガチャ", "listener_name": "そら",
                                                    "draws": [{"local_id": "d1", "results": [{"name": "しおり"}]}]}, headers=h)
    assert r.status_code == 200, r.text
    tok = r.json()["dl_url"].rstrip("/").split("/")[-1]
    # 取り込み
    r = await client.post("/api/projects/import/local", json=_doc(device_key=DEV), headers=h)
    assert r.status_code == 201, r.text
    pid, tid = r.json()["project_id"], r.json()["id_mappings"]["listeners"]["l1"]
    # 同じリンクが、取り込んだプロジェクトのリスナーを指す
    d = (await client.get(f"/api/dl/{tok}")).json()
    assert d.get("is_archived") is False, d
    ts = (await client.get(f"/api/projects/{pid}/targets", headers=h)).json()
    items = ts["items"] if isinstance(ts, dict) else ts
    mine = [t for t in items if t["id"] == tid][0]
    assert mine["dl_token"] == tok
    # 取り込んだ後に回した分も同じリンクに届く
    sid = r.json()["id_mappings"]["gachas"]["g1"]
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": tid, "count": 1}, headers=h)).status_code == 200
    d = (await client.get(f"/api/dl/{tok}")).json()
    assert d["target_name"] == "そら" and (d["files"] or d["text_entries"])


async def test_without_device_key_new_link(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    r = await client.post("/api/local-links", json={"device_key": DEV, "gacha_name": "夏ガチャ", "listener_name": "そら",
                                                    "draws": [{"local_id": "d1", "results": [{"name": "しおり"}]}]}, headers=h)
    tok = r.json()["dl_url"].rstrip("/").split("/")[-1]
    r = await client.post("/api/projects/import/local", json=_doc(), headers=h)
    assert r.status_code == 201, r.text
    # 端末の目印が無ければ今までどおり（端末のリンクはそのまま）
    assert (await client.get(f"/api/dl/{tok}")).json().get("is_archived") is False
