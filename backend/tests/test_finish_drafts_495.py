"""ガチャを終える時に下書きを終えない（#495）。"""
from tests.test_finish_d9 import _set


async def _draft(client, h, pid, name="下書き"):
    return (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": name, "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()["id"]


async def _status(client, h, pid, sid):
    return (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}", headers=h)).json()["status"]


async def test_finish_project_leaves_drafts_and_hides_them_from_public_page(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = (await client.post("/api/projects", json={"name": "公開の企画"}, headers=h)).json()["id"]
    await client.patch(f"/api/projects/{pid}", json={"is_public": True}, headers=h)
    live = await _set(client, h, pid, "有効")
    draft = await _draft(client, h, pid, "まだ秘密の下書き")

    r = await client.post(f"/api/projects/{pid}/finish", headers=h)

    assert r.status_code == 200, r.text
    assert r.json() == {"finished": 1, "gacha_set_ids": [live]}
    assert await _status(client, h, pid, live) == "distributed"
    assert await _status(client, h, pid, draft) == "draft"
    page = await client.get(f"/api/public/projects/{pid}")
    assert page.status_code == 200, page.text
    assert [x["name"] for x in page.json()["sets"]] == ["有効"]
    # 元に戻す（返った id を有効にする）でも下書きは有効にならない
    for sid in r.json()["gacha_set_ids"]:
        await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/activate", headers=h)
    assert await _status(client, h, pid, draft) == "draft"


async def test_archive_refuses_draft(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = (await client.post("/api/projects", json={"name": "企画"}, headers=h)).json()["id"]
    draft = await _draft(client, h, pid)

    r = await client.post(f"/api/projects/{pid}/gacha-sets/{draft}/archive", headers=h)

    assert r.status_code == 400
    assert "下書き" in r.json()["detail"]
    assert await _status(client, h, pid, draft) == "draft"


async def test_archive_active_still_works(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = (await client.post("/api/projects", json={"name": "企画"}, headers=h)).json()["id"]
    sid = await _set(client, h, pid)
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/archive", headers=h)).status_code == 200
    assert await _status(client, h, pid, sid) == "distributed"
