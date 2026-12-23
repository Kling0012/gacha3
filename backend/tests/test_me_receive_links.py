"""視聴者の「自分の景品」: 一覧（#93）と外す（#94）。"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.config import settings
from app.middleware import rate_limit
from app.models.receive_link import ViewerReceiveLink
from app.models.target import Target


@pytest.fixture(autouse=True)
def _memory_short_limiter(monkeypatch):
    async def no_redis():
        return None
    monkeypatch.setattr(rate_limit, "_get_redis", no_redis)
    rate_limit._short_fail_memory.clear()
    rate_limit._short_block_memory.clear()
    yield
    rate_limit._short_fail_memory.clear()
    rate_limit._short_block_memory.clear()


async def _add(client, token, dl_token):
    r = await client.post("/api/me/receive-links", json={"link": f"https://x/dl/{dl_token}"}, headers={"Authorization": f"Bearer {token}"})
    assert r.status_code in (200, 201), r.text
    return r.json()


async def test_list_then_rotated(client, test_user_token, test_other_user_token, test_project, test_target, test_target2):
    viewer = {"Authorization": f"Bearer {test_other_user_token}"}
    a = await _add(client, test_other_user_token, test_target.dl_token)
    b = await _add(client, test_other_user_token, test_target2.dl_token)
    rows = (await client.get("/api/me/receive-links", headers=viewer)).json()
    assert [r["id"] for r in rows] == [b["id"], a["id"]]
    assert all(r["status"] == "ok" and r["dl_url"] and r["file_count"] == 0 for r in rows)
    owner = {"Authorization": f"Bearer {test_user_token}"}
    assert (await client.post(f"/api/projects/{test_project.id}/targets/{test_target.id}/rotate-token", headers=owner)).status_code == 200
    rows = {r["id"]: r for r in (await client.get("/api/me/receive-links", headers=viewer)).json()}
    assert (rows[a["id"]]["status"], rows[a["id"]]["dl_url"], rows[a["id"]]["file_count"]) == ("rotated", None, None)
    assert rows[b["id"]]["status"] == "ok"
    # 他人には出ない
    assert (await client.get("/api/me/receive-links", headers=owner)).json() == []


async def test_delete_own_only(client, test_user_token, test_other_user_token, test_target):
    a = await _add(client, test_other_user_token, test_target.dl_token)
    before = (await client.get(f"/api/dl/{test_target.dl_token}")).json()
    owner = {"Authorization": f"Bearer {test_user_token}"}
    assert (await client.delete(f"/api/me/receive-links/{a['id']}", headers=owner)).status_code == 404
    viewer = {"Authorization": f"Bearer {test_other_user_token}"}
    assert len((await client.get("/api/me/receive-links", headers=viewer)).json()) == 1
    r = await client.delete(f"/api/me/receive-links/{a['id']}", headers=viewer)
    assert r.status_code == 204 and r.content == b""
    assert (await client.get("/api/me/receive-links", headers=viewer)).json() == []
    assert (await client.get(f"/api/dl/{test_target.dl_token}")).json() == before


async def test_invalid_claims_trigger_short_link_lockout_while_valid_links_still_work(
    client, test_other_user_token, test_target
):
    headers = {"Authorization": f"Bearer {test_other_user_token}"}

    statuses = []
    for i in range(settings.SHORT_LINK_FAIL_LIMIT + 2):
        link = (
            f"https://example.com/s/TESTCODE{i:02d}"
            if i % 2 == 0
            else f"https://example.com/dl/nonexistent-token-{i:02d}"
        )
        res = await client.post("/api/me/receive-links", json={"link": link}, headers=headers)
        statuses.append(res.status_code)
        if i >= settings.SHORT_LINK_FAIL_LIMIT:
            assert res.status_code == 429
            assert res.headers["Retry-After"] == str(settings.SHORT_LINK_BLOCK_SECONDS)

    assert statuses[: settings.SHORT_LINK_FAIL_LIMIT] == [404] * settings.SHORT_LINK_FAIL_LIMIT
    assert 429 in statuses

    # Valid /s/{code} and /dl/{token} claims still work from the blocked IP
    ok_short = await client.post(
        "/api/me/receive-links",
        json={"link": f"https://example.com/s/{test_target.short_code}"},
        headers=headers,
    )
    assert ok_short.status_code == 201
    ok_long = await client.post(
        "/api/me/receive-links",
        json={"link": f"https://example.com/dl/{test_target.dl_token}"},
        headers=headers,
    )
    assert ok_long.status_code == 200


async def test_expired_guest_target_cannot_be_claimed(
    client, db_session, test_other_user_token, test_project
):
    headers = {"Authorization": f"Bearer {test_other_user_token}"}
    expired_target = Target(
        project_id=test_project.id,
        name="期限切れゲスト",
        dl_token=Target.generate_dl_token(),
        short_code="EXPIRED001",
        expires_at=datetime.now(timezone.utc) - timedelta(seconds=10),
    )
    active_guest_target = Target(
        project_id=test_project.id,
        name="有効ゲスト",
        dl_token=Target.generate_dl_token(),
        short_code="ACTIVEG001",
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
    )
    db_session.add_all([expired_target, active_guest_target])
    await db_session.commit()

    # Expired guest link via /s/{code} is rejected with no row created or metadata leaked
    res_short = await client.post(
        "/api/me/receive-links",
        json={"link": "https://example.com/s/EXPIRED001"},
        headers=headers,
    )
    assert res_short.status_code in (404, 410)
    assert "期限切れゲスト" not in res_short.text

    # Expired guest link via /dl/{token} is also rejected
    res_long = await client.post(
        "/api/me/receive-links",
        json={"link": f"https://example.com/dl/{expired_target.dl_token}"},
        headers=headers,
    )
    assert res_long.status_code in (404, 410)
    assert "期限切れゲスト" not in res_long.text

    saved = (await db_session.scalars(select(ViewerReceiveLink))).all()
    assert saved == []

    # Active (unexpired) guest link can still be claimed
    res_active = await client.post(
        "/api/me/receive-links",
        json={"link": "https://example.com/s/ACTIVEG001"},
        headers=headers,
    )
    assert res_active.status_code == 201
    assert res_active.json()["target_name"] == "有効ゲスト"

