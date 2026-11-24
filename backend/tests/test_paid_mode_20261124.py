"""参加者と配信者の切り替え（2026-11-24 段 6）。見せ方だけ、NULL は配信者。"""


async def test_mode_switch(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    assert (await client.get("/api/auth/me", headers=h)).json()["user"]["last_mode"] is None
    assert (await client.put("/api/me/mode", headers=h, json={"mode": "viewer"})).json() == {"mode": "viewer"}
    assert (await client.get("/api/auth/me", headers=h)).json()["user"]["last_mode"] == "viewer"
    assert (await client.put("/api/me/mode", headers=h, json={"mode": "admin"})).status_code == 422
    # 参加者でも配信者の API は今まで通り
    assert (await client.get("/api/projects", headers=h)).status_code == 200
