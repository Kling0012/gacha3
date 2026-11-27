"""イベント（プロジェクト）が多いときの自分の一覧（#352）: 探す・並べ替え・ピン留め・最近使った順・戻す・ページ分け。"""
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update

from app.models.project import Project, ProjectStatus
from app.models.target import Target
from app.models.gacha import GachaSet


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


URL = "/api/projects/user/my-projects"


async def _make(db, owner, n, prefix="イベント"):
    base = datetime(2026, 1, 1, tzinfo=timezone.utc)
    ps = [Project(name=f"{prefix}{i:03d}", created_by=owner.id, created_at=base + timedelta(hours=i)) for i in range(n)]
    db.add_all(ps)
    await db.commit()
    return ps


@pytest.mark.asyncio
async def test_no_args_is_same_as_before(client: AsyncClient, db_session, test_user, test_user_token, test_other_project):
    ps = await _make(db_session, test_user, 3)
    ps[0].status = ProjectStatus.ARCHIVED.value
    ps[1].pinned = True
    await db_session.commit()
    r = await client.get(URL, headers=_h(test_user_token))
    assert r.status_code == 200
    body = r.json()
    # 全件・アーカイブも含む・作った順の新しい順（ピン留めでも並びは変えない）・他人の物は出ない
    assert [p["name"] for p in body["projects"]] == ["イベント002", "イベント001", "イベント000"]
    assert body["total"] == 3
    assert {"id", "name", "status", "target_count", "file_count", "gacha_set_count", "pinned", "last_used_at"} <= set(body["projects"][0])


@pytest.mark.asyncio
async def test_paging_120(client: AsyncClient, db_session, test_user, test_user_token):
    await _make(db_session, test_user, 120)
    r = await client.get(URL, params={"page_size": 30, "sort": "created"}, headers=_h(test_user_token))
    body = r.json()
    assert len(body["projects"]) == 30 and body["total"] == 120
    r4 = (await client.get(URL, params={"page_size": 30, "page": 4, "sort": "created"}, headers=_h(test_user_token))).json()
    assert len(r4["projects"]) == 30 and r4["projects"][-1]["name"] == "イベント000"
    assert (await client.get(URL, params={"page_size": 101}, headers=_h(test_user_token))).status_code == 422


@pytest.mark.asyncio
async def test_q_status_sort_and_pinned_first(client: AsyncClient, db_session, test_user, test_user_token):
    ps = await _make(db_session, test_user, 5)
    ps[2].name = "夏祭り"
    ps[3].status = ProjectStatus.ARCHIVED.value
    ps[0].pinned = True
    now = datetime.now(timezone.utc)
    ps[1].last_used_at = now - timedelta(minutes=5)
    ps[4].last_used_at = now - timedelta(hours=3)
    await db_session.commit()
    h = _h(test_user_token)
    q = (await client.get(URL, params={"q": "祭"}, headers=h)).json()
    assert [p["name"] for p in q["projects"]] == ["夏祭り"] and q["total"] == 1
    act = (await client.get(URL, params={"status": "active", "sort": "created"}, headers=h)).json()
    assert [p["name"] for p in act["projects"]] == ["イベント000", "イベント004", "夏祭り", "イベント001"]
    assert act["status_counts"] == {"active": 4, "archived": 1}
    arc = (await client.get(URL, params={"status": "archived"}, headers=h)).json()
    assert [p["name"] for p in arc["projects"]] == ["イベント003"]
    used = (await client.get(URL, params={"sort": "used", "status": "all"}, headers=h)).json()
    # ピン留め → 最近使った順 → まだ使っていない物は作った順の新しい順
    assert [p["name"] for p in used["projects"]] == ["イベント000", "イベント001", "イベント004", "イベント003", "夏祭り"]
    name = (await client.get(URL, params={"sort": "name", "status": "active"}, headers=h)).json()
    assert name["projects"][0]["name"] == "イベント000" and name["projects"][-1]["name"] == "夏祭り"
    assert (await client.get(URL, params={"sort": "bogus"}, headers=h)).status_code == 422


@pytest.mark.asyncio
async def test_counts_are_batched_and_correct(client: AsyncClient, db_session, test_user, test_user_token):
    a, b = await _make(db_session, test_user, 2)
    db_session.add_all([Target(project_id=a.id, name="x", dl_token="t-x"), Target(project_id=a.id, name="y", dl_token="t-y"),
                        Target(project_id=a.id, name="z", dl_token="t-z", is_archived=True),
                        GachaSet(project_id=b.id, name="g1"), GachaSet(project_id=b.id, name="g2")])
    await db_session.commit()
    rows = {p["name"]: p for p in (await client.get(URL, headers=_h(test_user_token))).json()["projects"]}
    assert (rows["イベント000"]["target_count"], rows["イベント000"]["gacha_set_count"]) == (2, 0)
    assert (rows["イベント001"]["target_count"], rows["イベント001"]["gacha_set_count"]) == (0, 2)


@pytest.mark.asyncio
async def test_pin_and_unarchive_own_only(client: AsyncClient, db_session, test_user_token, test_project, test_other_user_token, test_other_project):
    h = _h(test_user_token)
    r = await client.patch(f"/api/projects/{test_project.id}", json={"pinned": True}, headers=h)
    assert r.status_code == 200 and r.json()["pinned"] is True
    assert (await client.get(f"/api/projects/{test_project.id}", headers=h)).json()["pinned"] is True
    # 名前だけ変えてもピン留めは外れない
    assert (await client.patch(f"/api/projects/{test_project.id}", json={"name": "改名"}, headers=h)).json()["pinned"] is True
    assert (await client.post(f"/api/projects/{test_project.id}/archive", headers=h)).json()["status"] == "archived"
    r = await client.post(f"/api/projects/{test_project.id}/unarchive", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "active"
    # 他人のは触れない
    assert (await client.patch(f"/api/projects/{test_other_project.id}", json={"pinned": True}, headers=h)).status_code == 403
    assert (await client.post(f"/api/projects/{test_other_project.id}/unarchive", headers=h)).status_code == 403
    await db_session.refresh(test_other_project)
    assert test_other_project.pinned is False


@pytest.mark.asyncio
async def test_last_used_touched_by_owner_and_throttled(client: AsyncClient, db_session, test_user_token, test_project, test_other_user_token):
    assert test_project.last_used_at is None
    h = _h(test_user_token)
    assert (await client.get(f"/api/projects/{test_project.id}/dashboard", headers=h)).status_code == 200
    first = (await db_session.scalar(select(Project.last_used_at).where(Project.id == test_project.id).execution_options(populate_existing=True)))
    assert first is not None
    # 1 分以内はもう一度書かない
    assert (await client.get(f"/api/projects/{test_project.id}/gacha-sets", headers=h)).status_code == 200
    again = await db_session.scalar(select(Project.last_used_at).where(Project.id == test_project.id).execution_options(populate_existing=True))
    assert again == first
    # 1 分より前なら書く
    old = datetime.now(timezone.utc) - timedelta(minutes=2)
    await db_session.execute(update(Project).where(Project.id == test_project.id).values(last_used_at=old))
    await db_session.commit()
    await client.get(f"/api/projects/{test_project.id}/gacha-sets", headers=h)
    later = await db_session.scalar(select(Project.last_used_at).where(Project.id == test_project.id).execution_options(populate_existing=True))
    assert later.replace(tzinfo=None) > old.replace(tzinfo=None)
    # 他人が開こうとしても（403）時刻は変わらない
    await db_session.execute(update(Project).where(Project.id == test_project.id).values(last_used_at=old))
    await db_session.commit()
    assert (await client.get(f"/api/projects/{test_project.id}/dashboard", headers=_h(test_other_user_token))).status_code == 403
    still = await db_session.scalar(select(Project.last_used_at).where(Project.id == test_project.id).execution_options(populate_existing=True))
    assert still.replace(tzinfo=None) == old.replace(tzinfo=None)
    row = [p for p in (await client.get(URL, headers=h)).json()["projects"] if p["id"] == test_project.id][0]
    assert row["last_used_at"] is not None
