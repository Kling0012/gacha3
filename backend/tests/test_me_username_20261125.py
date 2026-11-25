"""設定の画面のユーザー名の変更（2026-11-25）。作成の時の欄と同じ users.username。"""


async def test_set_username(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    r = await client.put("/api/me/username", headers=h, json={"username": " 新しい 名前 "})
    assert r.status_code == 200 and r.json() == {"username": " 新しい 名前 "}
    assert (await client.get("/api/auth/me", headers=h)).json()["user"]["username"] == " 新しい 名前 "
    assert (await client.put("/api/me/username", headers=h, json={"username": "   "})).status_code == 400
    assert (await client.put("/api/me/username", headers=h, json={"username": "あ" * 101})).status_code == 400
    assert (await client.put("/api/me/username", headers=h, json={"username": "あ" * 100})).status_code == 200


async def test_set_username_needs_login(client):
    assert (await client.put("/api/me/username", json={"username": "x"})).status_code == 401
