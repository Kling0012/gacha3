"""#518: メンバーを唯一のイベントから外しても、人（リスナー）は自動でアーカイブしない。
別のイベントに同じ名前で足し直すと同じ人になり、pt の残高が見える（案 1、持ち主の決定）。"""
from app.models.listener import Listener


async def test_readd_by_name_after_removing_from_only_event_finds_same_person(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    e1 = (await client.post("/api/projects", json={"name": "E1"}, headers=h)).json()["id"]
    e2 = (await client.post("/api/projects", json={"name": "E2"}, headers=h)).json()["id"]
    a = (await client.post(f"/api/projects/{e1}/targets", json={"name": "Aさん"}, headers=h)).json()
    lid = a["listener_id"]
    assert (await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": 500}, headers=h)).status_code == 201

    assert (await client.delete(f"/api/projects/{e1}/targets/{a['id']}", headers=h)).status_code in (200, 204)
    lis = await db_session.get(Listener, lid)
    await db_session.refresh(lis)
    assert lis.is_archived is False  # 人は残る

    b = await client.post(f"/api/projects/{e2}/targets", json={"name": "Aさん"}, headers=h)
    assert b.status_code == 201, b.text
    assert b.json()["listener_id"] == lid
    assert (await client.get(f"/api/listeners/{lid}", headers=h)).json()["pt_balance"] == 500
