"""サイト管理のログインなしの預かり分（#417）: 合計と一覧、リンクごとの停止、サイト管理者以外は 404。"""
import sqlalchemy as sa

from app.models.file import File
from app.models.target import Target
from tests.test_guest_links_389 import _body, _draw, _memory_limits, _post  # noqa: F401  回数制限は手元の数え方

URL = "/api/auth/admin/guest-links"


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _target(db, dl_url) -> Target:
    t = await db.scalar(sa.select(Target).where(Target.dl_token == dl_url.split("/dl/")[1]))
    await db.refresh(t)
    return t


async def _two_guest_links_and_one_signed_in(client, token):
    g1 = (await _post(_body())).json()
    g2 = (await _post(_body(listener="あお", draws=[_draw("d9", ["スタンプ", "メダル"])]))).json()
    s = (await _post({**_body(), "guest": False}, headers=_h(token))).json()
    return g1, g2, s


async def test_admin_sees_total_count_and_bytes_per_link(client, db_session, test_user_token, super_admin_token):
    g1, g2, s = await _two_guest_links_and_one_signed_in(client, test_user_token)
    t1, t2, ts = [await _target(db_session, x["dl_url"]) for x in (g1, g2, s)]
    r = await client.get(URL, headers=_h(super_admin_token))
    assert r.status_code == 200, r.text
    j = r.json()
    assert (j["count"], j["total_bytes"]) == (2, t1.guest_bytes + t2.guest_bytes)
    assert [(x["id"], x["bytes"], x["expired"]) for x in j["items"]] == [(t2.id, t2.guest_bytes, False), (t1.id, t1.guest_bytes, False)]
    assert all(x["created_at"] and x["expires_at"] for x in j["items"])
    assert ts.id not in [x["id"] for x in j["items"]]  # ログインした人のリンクは並べない
    p2 = (await client.get(URL, params={"page": 2, "page_size": 1}, headers=_h(super_admin_token))).json()
    assert ([x["id"] for x in p2["items"]], p2["count"]) == ([t1.id], 2)


async def test_stop_makes_only_that_link_410_and_keeps_files(client, db_session, test_user_token, super_admin_token):
    g1, g2, s = await _two_guest_links_and_one_signed_in(client, test_user_token)
    t1, t2 = await _target(db_session, g1["dl_url"]), await _target(db_session, g2["dl_url"])
    before = (await _target(db_session, g2["dl_url"])).expires_at, t1.guest_bytes
    files = await db_session.scalar(sa.select(sa.func.count()).select_from(File))
    r = await client.post(f"{URL}/{t1.id}/disable", headers=_h(super_admin_token))
    assert r.status_code == 200, r.text
    assert (r.json()["id"], r.json()["expired"]) == (t1.id, True)
    gone = await client.get(g1["dl_url"].replace("/dl/", "/api/dl/"))
    assert (gone.status_code, gone.json()) == (410, {"detail": "期限切れです"})
    for other in (g2, s):
        assert (await client.get(other["dl_url"].replace("/dl/", "/api/dl/"))).status_code == 200
    assert ((await _target(db_session, g2["dl_url"])).expires_at, (await _target(db_session, g1["dl_url"])).guest_bytes) == before
    assert await db_session.scalar(sa.select(sa.func.count()).select_from(File)) == files  # 消すのは後始末
    j = (await client.get(URL, headers=_h(super_admin_token))).json()
    assert [(x["id"], x["expired"]) for x in j["items"]] == [(t2.id, False), (t1.id, True)]


async def test_stopped_link_is_left_to_the_expiry_cleanup(client, db_session, super_admin_token):
    from app.services import guest_links
    g = (await _post(_body())).json()
    t = await _target(db_session, g["dl_url"])
    assert (await client.post(f"{URL}/{t.id}/disable", headers=_h(super_admin_token))).status_code == 200
    assert await guest_links.purge_expired(db_session) == 1
    assert (await client.get(URL, headers=_h(super_admin_token))).json()["count"] == 0


async def test_non_admin_gets_404_and_changes_nothing(client, db_session, test_user_token):
    g = (await _post(_body())).json()
    t = await _target(db_session, g["dl_url"])
    for h in ({}, _h(test_user_token), _h("example-not-a-token")):
        assert (await client.get(URL, headers=h)).status_code == 404
        assert (await client.post(f"{URL}/{t.id}/disable", headers=h)).status_code == 404
    assert (await client.get(g["dl_url"].replace("/dl/", "/api/dl/"))).status_code == 200


async def test_stop_refuses_signed_in_and_unknown_links(client, db_session, test_user_token, super_admin_token):
    s = (await _post({**_body(), "guest": False}, headers=_h(test_user_token))).json()
    ts = await _target(db_session, s["dl_url"])
    for tid in (ts.id, 999999):
        assert (await client.post(f"{URL}/{tid}/disable", headers=_h(super_admin_token))).status_code == 404
    assert (await _target(db_session, s["dl_url"])).expires_at is None
    assert (await client.get(s["dl_url"].replace("/dl/", "/api/dl/"))).status_code == 200
