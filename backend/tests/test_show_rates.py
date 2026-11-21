"""受け取りページの排出率（#109）。"""
from tests.test_p0_integration import _setup


async def test_rates_only_when_enabled_and_toggle_after_rolls(client, test_user_token, test_project, test_target):
    base, h, ids = await _setup(client, test_user_token, test_project.id, weights=(3, 1))
    r = (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 3}, headers=h)).json()
    assert r["total_rolls"] >= 3
    page = (await client.get(f"/api/dl/{test_target.dl_token}")).json()
    assert page["rates"] == []  # 既定は出さない
    s = (await client.patch(base, json={"show_rates": True}, headers=h))
    assert s.status_code == 200 and s.json()["show_rates"] is True  # 回した後でも変えられる
    page = (await client.get(f"/api/dl/{test_target.dl_token}")).json()
    (rate,) = page["rates"]
    assert {p["name"]: p["percent"] for p in rate["prizes"]} == {"ふつう": 75.0, "レア": 25.0}
    assert [t["name"] for t in rate["tags"]] == ["SSR", "N"] and sum(t["percent"] for t in rate["tags"]) == 100.0
    # 中身の変更は今までどおり回した後は不可
    assert (await client.patch(base, json={"show_rates": False, "draw_mode": "exhaustible_set"}, headers=h)).status_code == 400
    assert (await client.patch(base, json={"show_rates": False}, headers=h)).json()["show_rates"] is False
    assert (await client.get(f"/api/dl/{test_target.dl_token}")).json()["rates"] == []


async def test_copy_keeps_show_rates(client, test_user_token, test_project):
    base, h, _ = await _setup(client, test_user_token, test_project.id)
    await client.patch(base, json={"show_rates": True}, headers=h)
    r = await client.post(f"{base}/copy", json={}, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["show_rates"] is True
