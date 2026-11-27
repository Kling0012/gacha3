"""画面とエラーの呼び方を「プロジェクト」から「イベント」にそろえた（2026-11-27 利用者）。"""


async def test_missing_event_says_event(client, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    r = await client.get("/api/projects/999999", headers=h)
    assert r.status_code == 404
    assert r.json()["detail"] == "イベントが見つかりません"
    assert "プロジェクト" not in r.text


async def test_archive_message_says_event(client, test_user_token, test_project):
    h = {"Authorization": f"Bearer {test_user_token}"}
    r = await client.post(f"/api/projects/{test_project.id}/archive", headers=h)
    assert r.status_code == 200
    assert r.json()["message"] == "イベントをアーカイブしました"
