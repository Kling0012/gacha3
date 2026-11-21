"""ダッシュボードの数（設計案 6 章）。"""
from tests.test_p0_integration import _setup


async def test_dashboard_counts(client, test_user_token, test_other_user_token, test_project, test_target):
    base, h, _ = await _setup(client, test_user_token, test_project.id, pt_per_roll=100, bundle=None)
    await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 3}, headers=h)
    d = (await client.get(f"/api/projects/{test_project.id}/dashboard", headers=h)).json()
    assert d["rolls_total"] == 3 and d["rolls_today"] == 3 and d["pt_total"] == 300
    assert d["listeners"] == 1 and d["unopened"] == 1 and d["sets"].get("active") == 1
    assert (await client.get(f"/api/projects/{test_project.id}/dashboard", headers={"Authorization": f"Bearer {test_other_user_token}"})).status_code == 403
