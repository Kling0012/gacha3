"""視聴者の「自分の景品」: 一覧（#93）と外す（#94）。"""


async def _add(client, token, dl_token):
    r = await client.post("/api/me/receive-links", json={"link": f"https://x/dl/{dl_token}"}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code in (200, 201), r.text
    return r.json()


async def test_list_then_rotated(client, test_user_token, test_other_user_token, test_project, test_target, test_target2):
    viewer = {"Authorization": f"Bearer {test_other_user_token}"}
    a = await _add(client, test_other_user_token, test_target.dl_token)
    b = await _add(client, test_other_user_token, test_target2.dl_token)
    rows = (await client.get("/api/me/receive-links", headers=viewer)).json()
    assert [r["id"] for r in rows] == [b["id"], a["id"]]
    assert all(r["status"] == "ok" and r["dl_url"] and r["file_count"] == 0 for r in rows)
    owner = {"Authorization": f"Bearer {test_user_token}"}
    assert (await client.post(f"/api/projects/{test_project.id}/targets/{test_target.id}/rotate-token", headers=owner)).status_code == 200
    rows = {r["id"]: r for r in (await client.get("/api/me/receive-links", headers=viewer)).json()}
    assert (rows[a["id"]]["status"], rows[a["id"]]["dl_url"], rows[a["id"]]["file_count"]) == ("rotated", None, None)
    assert rows[b["id"]]["status"] == "ok"
    # 他人には出ない
    assert (await client.get("/api/me/receive-links", headers=owner)).json() == []


async def test_delete_own_only(client, test_user_token, test_other_user_token, test_target):
    a = await _add(client, test_other_user_token, test_target.dl_token)
    before = (await client.get(f"/api/dl/{test_target.dl_token}")).json()
    owner = {"Authorization": f"Bearer {test_user_token}"}
    assert (await client.delete(f"/api/me/receive-links/{a['id']}", headers=owner)).status_code == 404
    viewer = {"Authorization": f"Bearer {test_other_user_token}"}
    assert len((await client.get("/api/me/receive-links", headers=viewer)).json()) == 1
    r = await client.delete(f"/api/me/receive-links/{a['id']}", headers=viewer)
    assert r.status_code == 204 and r.content == b""
    assert (await client.get("/api/me/receive-links", headers=viewer)).json() == []
    assert (await client.get(f"/api/dl/{test_target.dl_token}")).json() == before
