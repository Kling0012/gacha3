"""#605（#578 の続き）: まとめたメンバーの参加が同じイベントに 2 つ残っていても、記録ごとの書き出し・取り込みのあと、
配布の記録（参加×イベントで 1 行）はその人に 1 行だけ入り、もう一度引いても 500 にならない。

まとめる時は、ファイルの一覧は足し合わせ（重なりは 1 つ）、受け取り済みの印はどちらかが受け取り済みなら受け取り済みにする。
"""
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models.distribution import Distribution
from tests.test_import_dedupe_578 import _event_with_merged_members, _import


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def test_import_after_merge_keeps_one_distribution(client, test_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid, _, ta, tb = await _event_with_merged_members(client, h, haipos=False)
    extra = (await client.post(f"/api/projects/{pid}/files/text", json={"label": "y", "content": "y"}, headers=h)).json()["id"]
    rows = {d.target_id: d for d in (await db_session.scalars(select(Distribution).where(Distribution.project_id == pid))).all()}
    assert set(rows) == {ta, tb}
    fx = rows[ta].file_ids[0]
    # 2 人目の配布には別のファイルもあり、受け取り済み
    at = datetime(2026, 11, 1, tzinfo=timezone.utc)
    rows[tb].file_ids = [fx, extra]
    rows[tb].is_downloaded = True
    rows[tb].downloaded_at = at
    await db_session.commit()

    nsid, targets = await _import(client, h, pid)
    assert len(targets) == 1  # 同じ人は 1 つの参加にまとまる
    t = targets[0]
    tid, npid = t["id"], t["project_id"]
    dists = (await db_session.scalars(select(Distribution).where(Distribution.project_id == npid))).all()
    assert [(d.target_id, d.file_ids, d.is_downloaded) for d in dists] == [(tid, [fx, extra], True)]
    assert dists[0].downloaded_at.replace(tzinfo=timezone.utc) == at
    assert dists[0].download_token

    # 取り込んだイベントで、その人がもう一度引ける
    r = await client.post(f"/api/projects/{npid}/gacha-sets/{nsid}/roll", json={"target_id": tid, "count": 1}, headers=h)
    assert r.status_code == 200, r.text
