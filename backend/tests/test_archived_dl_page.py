"""保管したリスナーの受け取りページ API は中身を返さない（#121）。"""
from tests.test_p0_integration import _setup


async def test_archived_target_dl_page_is_empty(client, test_user_token, test_project, test_target):
    base, h, _ = await _setup(client, test_user_token, test_project.id)
    assert (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 3}, headers=h)).status_code == 200
    before = (await client.get(f"/api/dl/{test_target.dl_token}")).json()
    assert before["files"] or before["text_entries"]
    assert (await client.delete(f"/api/projects/{test_project.id}/targets/{test_target.id}", headers=h)).status_code in (200, 204)
    page = (await client.get(f"/api/dl/{test_target.dl_token}")).json()
    assert page["is_archived"] is True
    assert page["files"] == [] and page["text_entries"] == [] and page["common_files"] == [] and page["common_text_entries"] == []
    assert page["total_files"] == 0 and page["rates"] == []


async def test_receive_link_not_found_is_japanese(client, test_user_token):
    r = await client.post("/api/me/receive-links", json={"link": "https://example.com/dl/nope"}, headers={"Authorization": f"Bearer {test_user_token}"})
    assert r.status_code == 404 and r.json()["detail"] != "Not Found" and "受け取りリンク" in r.json()["detail"]
