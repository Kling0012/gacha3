"""pt の残高で並べる時、記録の無い人は 0 pt として並ぶ（#520、PostgreSQL では先頭に来ていた）。"""
from datetime import datetime, timezone

from app.models.listener import ListenerPtEntry


async def test_people_without_entries_sort_as_zero(client, db_session, test_user, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    uid = test_user.id
    ids = {}
    for name in ("none", "minus", "plus"):
        r = await client.post("/api/listeners", json={"name": name}, headers=h)
        assert r.status_code == 201, r.text
        ids[name] = r.json()["id"]
    assert (await client.post(f"/api/listeners/{ids['plus']}/pt-entries", json={"pt": 500}, headers=h)).status_code == 201
    # 残高がマイナスの人（#444 の経路で起きうる）は記録を直接入れる
    db_session.add(ListenerPtEntry(listener_id=ids["minus"], owner_id=uid, pt=-100, occurred_at=datetime.now(timezone.utc)))
    await db_session.commit()

    r = await client.get("/api/listeners?sort=pt_balance", headers=h)
    assert r.status_code == 200, r.text
    names = [p["name"] for p in r.json()["items"]]
    assert names == ["plus", "none", "minus"]
