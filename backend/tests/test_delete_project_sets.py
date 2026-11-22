"""ガチャが 2 つ以上・コピーしたガチャのあるプロジェクトを消せる（前は lazy="raise" の source_set で 500）。"""


async def _set(client, h, pid, name):
    return (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": name, "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()


async def test_delete_project_two_sets(client, test_user_token, test_project):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    await _set(client, h, pid, "a")
    await _set(client, h, pid, "b")
    r = await client.delete(f"/api/projects/{pid}", headers=h)
    assert r.status_code in (200, 204), r.text


async def test_delete_project_with_copied_set(client, test_user_token, test_project):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    s = await _set(client, h, pid, "元")
    c = await client.post(f"/api/projects/{pid}/gacha-sets/{s['id']}/copy", json={"name": "写し"}, headers=h)
    assert c.status_code in (200, 201), c.text
    r = await client.delete(f"/api/projects/{pid}", headers=h)
    assert r.status_code in (200, 204), r.text
