"""短い受け取りリンク /s/{code}（2026-11-22 利用者決定）。

- 長いリンク（dl_token、64 文字）はそのまま。人に渡すときだけ英数字 10 文字の別名を出す。
- 回数制限は存在しない code（失敗）だけ。正しい code は数えない・止めない、止まっている IP からでも開ける。
"""
import pytest

from app.middleware import rate_limit
from app.models.target import Target
from app.services.listeners import add_listener
from app.utils.short_code import PATTERN


@pytest.fixture(autouse=True)
def _memory_limiter(monkeypatch):
    async def no_redis():
        return None
    monkeypatch.setattr(rate_limit, "_get_redis", no_redis)
    rate_limit._short_fail_memory.clear()
    rate_limit._short_block_memory.clear()
    yield
    rate_limit._short_fail_memory.clear()
    rate_limit._short_block_memory.clear()


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _block_me(client):
    for i in range(20):
        r = await client.get(f"/api/s/zz{i:08d}")
        if r.status_code == 429:
            return
        assert r.status_code == 404
    raise AssertionError("でたらめな code の連打が止まらない")


async def test_target_short_code_redirects_to_long_link(client, test_target):
    assert PATTERN.match(test_target.short_code) and len(test_target.short_code) == 10
    r = await client.get(f"/api/s/{test_target.short_code}")
    assert r.status_code == 200 and r.json() == {"to": f"/dl/{test_target.dl_token}"}
    assert (await client.get(f"/api/dl/{test_target.dl_token}")).status_code == 200  # 長いリンクも今まで通り


async def test_listener_short_code_redirects_to_person_link(client, db_session, test_user):
    lis = await add_listener(db_session, test_user.id, "人")
    await db_session.commit()
    r = await client.get(f"/api/s/{lis.short_code}")
    assert r.status_code == 200 and r.json() == {"to": f"/dl/all/{lis.dl_token}"}


async def test_unknown_code_is_404_then_429(client):
    assert (await client.get("/api/s/nope")).status_code == 404
    await _block_me(client)
    assert (await client.get("/api/s/AAAAAAAAAA")).status_code == 429


async def test_correct_code_never_counted_or_blocked(client, test_target):
    for _ in range(50):
        assert (await client.get(f"/api/s/{test_target.short_code}")).status_code == 200
    assert not rate_limit._short_fail_memory  # 正しい code は数えない
    await _block_me(client)
    for _ in range(5):  # 止まっている IP からでも、正しい code は開ける
        assert (await client.get(f"/api/s/{test_target.short_code}")).status_code == 200
    assert (await client.get(f"/api/dl/{test_target.dl_token}")).status_code == 200


async def test_rotate_changes_short_code(client, test_user_token, test_project, test_target):
    old = test_target.short_code
    r = await client.post(f"/api/projects/{test_project.id}/targets/{test_target.id}/rotate-token", headers=_h(test_user_token))
    assert r.status_code == 200
    new = r.json()["share_url"]
    assert new.startswith("/s/") and new != f"/s/{old}"
    assert (await client.get(f"/api/s/{old}")).status_code == 404
    assert (await client.get(f"/api{new}")).json() == {"to": f"/dl/{r.json()['dl_token']}"}


async def test_list_and_archive_share_url(client, test_user_token, test_project, test_target):
    rows = (await client.get(f"/api/projects/{test_project.id}/targets", headers=_h(test_user_token))).json()
    items = rows["items"] if isinstance(rows, dict) else rows
    me = next(x for x in items if x["id"] == test_target.id)
    assert me["share_url"] == f"/s/{test_target.short_code}" and me["dl_url"] == f"/dl/{test_target.dl_token}"
    old = test_target.short_code
    assert (await client.delete(f"/api/projects/{test_project.id}/targets/{test_target.id}", headers=_h(test_user_token))).status_code in (200, 204)
    assert (await client.get(f"/api/s/{old}")).status_code == 404  # アーカイブで長いリンクと一緒に無効


async def test_person_detail_share_url(client, db_session, test_user, test_user_token, test_project):
    lis = await add_listener(db_session, test_user.id, "見る人")
    db_session.add(Target(project_id=test_project.id, name="見る人", dl_token=Target.generate_dl_token(), listener_id=lis.id))
    await db_session.commit()
    d = (await client.get(f"/api/listeners/{lis.id}", headers=_h(test_user_token))).json()
    assert d["share_url"] == f"/s/{lis.short_code}" and d["dl_url"] == f"/dl/all/{lis.dl_token}"
    assert d["participations"][0]["share_url"].startswith("/s/")


async def test_claim_receive_link_accepts_short_link(client, test_user_token, test_target):
    r = await client.post("/api/me/receive-links", json={"link": f"https://example.com/s/{test_target.short_code}"}, headers=_h(test_user_token))
    assert r.status_code in (200, 201), r.text


async def test_receive_link_and_short_link_share_failure_lockout(client, test_other_user_token, test_target):
    from app.config import settings

    headers = _h(test_other_user_token)
    half = settings.SHORT_LINK_FAIL_LIMIT // 2
    rest = settings.SHORT_LINK_FAIL_LIMIT - half

    for i in range(half):
        r = await client.get(f"/api/s/sh{i:08d}")
        assert r.status_code == 404

    for i in range(rest):
        r = await client.post(
            "/api/me/receive-links",
            json={"link": f"https://example.com/s/rc{i:08d}"},
            headers=headers,
        )
        assert r.status_code == 404

    # Both endpoints now observe the shared lockout for invalid lookups
    r_short = await client.get("/api/s/zz99999999")
    assert r_short.status_code == 429

    r_claim = await client.post(
        "/api/me/receive-links",
        json={"link": "https://example.com/s/zz99999998"},
        headers=headers,
    )
    assert r_claim.status_code == 429
    assert r_claim.headers["Retry-After"] == str(settings.SHORT_LINK_BLOCK_SECONDS)

    # Valid links still succeed from the blocked IP
    assert (await client.get(f"/api/s/{test_target.short_code}")).status_code == 200
    ok = await client.post(
        "/api/me/receive-links",
        json={"link": f"https://example.com/s/{test_target.short_code}"},
        headers=headers,
    )
    assert ok.status_code == 201

