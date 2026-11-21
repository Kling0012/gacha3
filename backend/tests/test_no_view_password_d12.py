"""閲覧パスワードを外す（D12）。送られても保存せず、他の項目はふつうに変わる。"""


async def test_password_is_ignored_on_create_and_update(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    r = await client.post("/api/projects", json={"name": "P", "password": "secret123"}, headers=h)
    assert r.status_code in (200, 201), r.text
    assert r.json()["has_password"] is False
    pid = r.json()["id"]
    r = await client.patch(f"/api/projects/{pid}", json={"password": "x1234567", "name": "Q"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["has_password"] is False and r.json()["name"] == "Q"
