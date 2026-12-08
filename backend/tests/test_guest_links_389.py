"""ログインなしの端末の受け取りリンク（#389、SPEC2 w2c）。外のネットワークには触れない（Redis は使わず手元の数え方）。"""
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
import sqlalchemy as sa
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.database import Base
from app.main import app
from app.middleware.rate_limit import _fallback_store
from app.models.gacha import GachaDraw
from app.models.project import Project
from app.models.target import Target
from app.models.user import User

DEV_A = "example-deviceaaaa0000000000000001"
DEV_B = "example-devicebbbb0000000000000002"


def _body(dev=DEV_A, listener="みるく", draws=None, gacha="デジタル"):
    return {"device_key": dev, "gacha_name": gacha, "listener_name": listener, "guest": True,
            "draws": draws if draws is not None else [_draw("d1", ["スタンプ", "ハズレ"])]}


def _draw(lid, names):
    return {"local_id": lid, "at": "2026-12-08T10:00:00+09:00", "kind": "count", "pt_spent": 0,
            "results": [{"name": n, "is_lose": n == "ハズレ", "is_pity": False, "tag": None} for n in names]}


async def _post(body, ip="10.0.0.1", headers=None):
    """IP を変えて送る（client の差し替えは app.dependency_overrides を使い回す）。"""
    async with AsyncClient(transport=ASGITransport(app=app, client=(ip, 1234)), base_url="http://test") as c:
        return await c.post("/api/local-links", json=body, headers=headers or {})


@pytest.fixture(autouse=True)
def _memory_limits():
    _fallback_store.clear()
    with patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        yield
    _fallback_store.clear()


async def _counts(db):
    return tuple([await db.scalar(sa.select(sa.func.count()).select_from(m)) for m in (User, Project, Target, GachaDraw)])


# ---- 発行

async def test_guest_publishes_and_page_opens(client, db_session):
    r = await client.post("/api/local-links", json=_body())
    assert r.status_code == 200, r.text
    j = r.json()
    exp = datetime.fromisoformat(j["expires_at"])
    assert abs(exp - (datetime.now(timezone.utc) + timedelta(days=30))) < timedelta(minutes=1)
    page = (await client.get(j["dl_url"].replace("/dl/", "/api/dl/"))).json()
    assert [x["original_name"] for x in page["text_entries"]] == ["スタンプ"]
    guest = await db_session.scalar(sa.select(User).where(User.is_guest.is_(True)))
    assert guest is not None and guest.password_hash.startswith("!")


async def test_signed_in_publish_has_no_expiry_or_limits(client, test_user_token, monkeypatch):
    monkeypatch.setattr(settings, "GUEST_DEVICE_BYTES", 1)
    monkeypatch.setattr(settings, "GUEST_SITE_BYTES", 1)
    h = {"Authorization": f"Bearer {test_user_token}"}
    for i in range(7):
        r = await client.post("/api/local-links", json={**_body(listener=f"人{i}"), "guest": False}, headers=h)
        assert r.status_code == 200, r.text
        assert r.json()["expires_at"] is None


async def test_new_link_6th_per_device_is_429(client):
    for i in range(5):
        assert (await _post(_body(listener=f"人{i}"), ip=f"10.0.1.{i}")).status_code == 200
    r = await _post(_body(listener="人5"), ip="10.0.1.99")
    assert r.status_code == 429 and r.headers["Retry-After"] == "3600"


async def test_new_link_6th_per_ip_is_429_across_devices(client):
    for i in range(3):
        assert (await _post(_body(listener=f"人{i}"))).status_code == 200
    for i in range(2):
        assert (await _post(_body(dev=DEV_B, listener=f"人{i}"))).status_code == 200
    assert (await _post(_body(dev=DEV_B, listener="人9"))).status_code == 429


async def test_adding_to_existing_link_passes_beyond_five(client):
    for i in range(7):
        r = await _post(_body(draws=[_draw(f"d{i}", ["スタンプ"])]))
        assert r.status_code == 200 and r.json()["added"] == 1


async def test_too_large_is_413_and_writes_nothing(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "GUEST_DEVICE_BYTES", 50)
    before = await _counts(db_session)
    r = await _post(_body(draws=[_draw("d1", ["スタンプ" * 20])]))
    assert r.status_code == 413
    assert await _counts(db_session) == before


async def test_site_total_full_is_503_for_guests_only(client, db_session, test_user_token, monkeypatch):
    assert (await _post(_body())).status_code == 200
    monkeypatch.setattr(settings, "GUEST_SITE_BYTES", 1)
    before = await _counts(db_session)
    assert (await _post(_body(dev=DEV_B))).status_code == 503
    assert await _counts(db_session) == before
    r = await _post({**_body(dev=DEV_B), "guest": False}, headers={"Authorization": f"Bearer {test_user_token}"})
    assert r.status_code == 200


async def test_without_guest_flag_and_login_is_401(client):
    assert (await _post({**_body(), "guest": False})).status_code == 401


# ---- 他の端末の物は取れない・混ざらない

async def test_other_device_gets_its_own_link_and_cannot_touch_others(client):
    a = (await _post(_body())).json()
    page_a = (await client.get(a["dl_url"].replace("/dl/", "/api/dl/"))).json()
    b = (await _post(_body(dev=DEV_B, draws=[_draw("d1", ["別の景品"]), _draw("d2", ["別の景品"])]))).json()
    assert b["dl_url"] != a["dl_url"] and b["project_id"] != a["project_id"]
    assert (await client.get(a["dl_url"].replace("/dl/", "/api/dl/"))).json() == page_a


async def test_device_key_is_not_stored_in_plain(client, db_session, test_user_token):
    assert (await _post(_body())).status_code == 200
    found = []
    for t in Base.metadata.sorted_tables:
        for row in (await db_session.execute(sa.select(t))).all():
            found += [t.name for v in row if isinstance(v, str) and DEV_A in v]
    assert found == []



# ---- 期限

async def _expire(db, dl_url):
    t = await db.scalar(sa.select(Target).where(Target.dl_token == dl_url.split("/dl/")[1]))
    t.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    await db.commit()
    return t


async def test_expired_link_is_410_on_every_receive_path(client, db_session):
    j = (await _post(_body())).json()
    tok = j["dl_url"].split("/dl/")[1]
    t = await _expire(db_session, j["dl_url"])
    paths = [f"/api/dl/{tok}", j["share_url"].replace("/s/", "/api/s/"), f"/api/download/{tok}", f"/api/download/{tok}/info",
             f"/api/download/{tok}/gacha-history", f"/api/download/{tok}/gacha-history/rolls?gacha_set_id=1",
             f"/api/download/{tok}/file/1", f"/api/download/{tok}/icon"]
    for p in paths:
        r = await client.get(p)
        assert (r.status_code, r.json()) == (410, {"detail": "期限切れです"}), p
    assert t.guest_bytes > 0  # 開いても中身は消さない（消すのは後始末）


async def test_adding_after_expiry_makes_a_new_link(client, db_session):
    j = (await _post(_body())).json()
    await _expire(db_session, j["dl_url"])
    k = (await _post(_body(draws=[_draw("d2", ["スタンプ"])]))).json()
    assert k["dl_url"] != j["dl_url"] and k["added"] == 1
    assert (await client.get(j["dl_url"].replace("/dl/", "/api/dl/"))).status_code == 410


async def test_info_has_expiry_only_for_guest_links(client, test_user_token):
    g = (await _post(_body())).json()
    info = (await client.get(g["dl_url"].replace("/dl/", "/api/download/") + "/info")).json()
    assert info["expires_at"] == g["expires_at"]
    s = (await _post({**_body(), "guest": False}, headers={"Authorization": f"Bearer {test_user_token}"})).json()
    assert "expires_at" not in (await client.get(s["dl_url"].replace("/dl/", "/api/download/") + "/info")).json()


async def test_cleanup_removes_expired_guest_records_and_keeps_signed_in(client, db_session, test_user_token):
    from app.models.file import File
    from app.services import guest_links
    g1 = (await _post(_body())).json()
    g2 = (await _post(_body(listener="あお", draws=[_draw("d9", ["スタンプ"])]))).json()
    s = (await _post({**_body(), "guest": False}, headers={"Authorization": f"Bearer {test_user_token}"})).json()
    t1 = await _expire(db_session, g1["dl_url"])
    ts = await _expire(db_session, s["dl_url"])  # ログインした人の物に期限が付いていても消さない
    draws = lambda tid: db_session.scalar(sa.select(sa.func.count()).select_from(GachaDraw).where(GachaDraw.target_id == tid))
    files = lambda pid: db_session.scalar(sa.select(sa.func.count()).select_from(File).where(File.project_id == pid))
    assert await guest_links.purge_expired(db_session) == 1
    assert (await draws(t1.id), t1.guest_bytes) == (0, 0)
    assert await draws(g2["target_id"]) == 1 and await files(g1["project_id"]) == 1  # 生きているリンクの景品は残す
    assert await draws(ts.id) == 1 and await files(s["project_id"]) == 1
    t2 = await _expire(db_session, g2["dl_url"])
    assert await guest_links.purge_expired(db_session) == 1
    assert (await draws(t2.id), await files(g1["project_id"])) == (0, 0)
    assert await db_session.get(Target, t1.id) is not None  # 410 を返すために行は残す
    assert (await client.get(g1["dl_url"].replace("/dl/", "/api/dl/"))).status_code == 410
    assert await draws(ts.id) == 1 and await files(s["project_id"]) == 1



# ---- ログイン後に移す

async def _claim(client, token, dev=DEV_A):
    return await client.post("/api/local-links/claim", json={"device_key": dev}, headers={"Authorization": f"Bearer {token}"})


async def _owner_of(db, dl_url):
    t = await db.scalar(sa.select(Target).where(Target.dl_token == dl_url.split("/dl/")[1]))
    await db.refresh(t)
    return t, await db.get(Project, t.project_id)


async def test_claim_lifts_expiry_and_same_device_adds_to_same_link(client, db_session, test_user, test_user_token):
    g = (await _post(_body())).json()
    r = await _claim(client, test_user_token)
    assert r.status_code == 200 and r.json()["project_id"] == g["project_id"]
    t, p = await _owner_of(db_session, g["dl_url"])
    assert (p.created_by, t.expires_at, t.guest_bytes) == (test_user.id, None, 0)
    h = {"Authorization": f"Bearer {test_user_token}"}
    k = (await _post({**_body(draws=[_draw("d2", ["スタンプ"])]), "guest": False}, headers=h)).json()
    assert (k["dl_url"], k["project_id"], k["added"], k["expires_at"]) == (g["dl_url"], g["project_id"], 1, None)


async def test_claim_does_not_move_expired_links(client, db_session, test_user, test_user_token):
    g1 = (await _post(_body())).json()
    g2 = (await _post(_body(listener="あお"))).json()
    await _expire(db_session, g1["dl_url"])
    assert (await _claim(client, test_user_token)).status_code == 200
    t1, p1 = await _owner_of(db_session, g1["dl_url"])
    t2, p2 = await _owner_of(db_session, g2["dl_url"])
    assert p2.created_by == test_user.id and p1.created_by != test_user.id
    assert (await client.get(g1["dl_url"].replace("/dl/", "/api/dl/"))).status_code == 410
    only_expired = (await _post(_body(dev=DEV_B))).json()
    await _expire(db_session, only_expired["dl_url"])
    assert (await _claim(client, test_user_token, DEV_B)).status_code == 204


async def test_claim_needs_the_device_key(client, db_session, test_user_token):
    g = (await _post(_body())).json()
    assert (await client.post("/api/local-links/claim", json={"device_key": DEV_A})).status_code == 401
    assert (await _claim(client, test_user_token, DEV_B)).status_code == 204
    t, p = await _owner_of(db_session, g["dl_url"])
    assert t.expires_at is not None and (await db_session.get(User, p.created_by)).is_guest


async def test_second_claim_does_nothing(client, db_session, test_user_token, test_other_user_token):
    g = (await _post(_body())).json()
    assert (await _claim(client, test_user_token)).status_code == 200
    assert (await _claim(client, test_user_token)).status_code == 204
    assert (await _claim(client, test_other_user_token)).status_code == 204
    _, p = await _owner_of(db_session, g["dl_url"])
    assert p.name == "端末のガチャ"


async def test_claim_keeps_it_separate_when_user_has_same_device_event(client, db_session, test_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    mine = (await _post({**_body(), "guest": False}, headers=h)).json()
    g = (await _post(_body())).json()
    assert (await _claim(client, test_user_token)).json()["project_id"] == g["project_id"]
    _, p = await _owner_of(db_session, g["dl_url"])
    assert (p.local_key, p.name) == (None, "ログイン前の端末のガチャ")
    again = (await _post({**_body(draws=[_draw("d3", ["スタンプ"])]), "guest": False}, headers=h)).json()
    assert (again["project_id"], again["dl_url"]) == (mine["project_id"], mine["dl_url"])



# ---- CDN に溜めない

NO_STORE = "no-store, no-cache, must-revalidate, private"


async def test_no_store_on_success_responses(client, test_user_token):
    r = await _post(_body())
    j = r.json()
    tok = j["dl_url"].split("/dl/")[1]
    got = [r, await _claim(client, test_user_token, DEV_B)]
    for p in (f"/api/dl/{tok}", f"/api/download/{tok}/info", f"/api/download/{tok}/gacha-history",
              f"/api/download/{tok}/gacha-history/rolls?gacha_set_id=1", j["share_url"].replace("/s/", "/api/s/")):
        got.append(await client.get(p))
    assert [(x.status_code < 300, x.headers.get("cache-control")) for x in got] == [(True, NO_STORE)] * len(got)


async def test_no_store_on_refusals(client, db_session, monkeypatch):
    j = (await _post(_body())).json()
    tok = j["dl_url"].split("/dl/")[1]
    got = [await _post({**_body(), "device_key": "../x"}), await _post({**_body(), "guest": False}),
           await client.post("/api/local-links/claim", json={"device_key": DEV_A}),
           await client.get(f"/api/download/{tok}"), await client.get(f"/api/download/{tok}/file/1")]
    monkeypatch.setattr(settings, "GUEST_CREATE_PER_HOUR", 0)
    got.append(await _post(_body(dev=DEV_B)))
    await _expire(db_session, j["dl_url"])
    got += [await client.get(f"/api/dl/{tok}"), await client.get(j["share_url"].replace("/s/", "/api/s/"))]
    assert [x.status_code for x in got] == [422, 401, 401, 404, 404, 429, 410, 410]
    assert {x.headers.get("cache-control") for x in got} == {NO_STORE}



# ---- ゲストはアカウントとして使えない

async def test_guest_cannot_log_in_or_receive_mail(client, db_session):
    from app.utils.security import create_access_token
    assert (await _post(_body())).status_code == 200
    guest = await db_session.scalar(sa.select(User).where(User.is_guest.is_(True)))
    r = await client.post("/api/auth/login", json={"email": guest.email, "password": "example-password"})
    assert r.status_code == 401
    me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {create_access_token({'sub': guest.id})}"})
    assert me.status_code == 401
    with patch("app.routers.auth.send_password_reset_email") as send:
        assert (await client.post("/api/auth/forgot-password", json={"email": guest.email})).status_code == 200
    send.assert_not_called()


# ---- サイト管理はアカウントだけを数えて並べる（ゲストが発行しても見え方が変わらない）

async def _admin(client, token, path):
    r = await client.get(f"/api/auth/admin/{path}", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    return r.json()


async def test_site_admin_list_has_no_guests(client, test_user, super_admin_token):
    before = await _admin(client, super_admin_token, "users")
    for i, dev in enumerate((DEV_A, DEV_B)):
        assert (await _post(_body(dev=dev), ip=f"10.0.2.{i}")).status_code == 200
    assert await _admin(client, super_admin_token, "users") == before
    # 件数の上限の枠もゲストに使わせない
    assert sorted(u["email"] for u in await _admin(client, super_admin_token, "users?limit=2")) == sorted(u["email"] for u in before)


async def test_site_admin_counts_skip_guests(client, test_user, super_admin_token):
    before = await _admin(client, super_admin_token, "stats")
    assert (await _post(_body())).status_code == 200
    assert await _admin(client, super_admin_token, "stats") == before


async def test_site_admin_usage_skips_guests_only(client, test_user_token, super_admin_token):
    path = "stats/usage?from=2026-12-08&to=2026-12-08"
    before = await _admin(client, super_admin_token, path)
    assert (await _post(_body())).status_code == 200
    assert await _admin(client, super_admin_token, path) == before
    # ログインした人の端末の引きは今まで通り数える
    assert (await _post({**_body(), "guest": False}, headers={"Authorization": f"Bearer {test_user_token}"})).status_code == 200
    assert (await _admin(client, super_admin_token, path))["draws"] == {"draws": 1, "rolls": 2}


def test_migration_by_revision():
    """migration w2_guest_links_001（revision ID で引く）: 列を足し、既存の行は今まで通りの値。戻すと消える。"""
    from pathlib import Path

    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory

    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))
    mig = ScriptDirectory.from_config(cfg).get_revision("w2_guest_links_001").module
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(255))")
        c.exec_driver_sql("CREATE TABLE targets (id INTEGER PRIMARY KEY, name VARCHAR(255))")
        c.exec_driver_sql("INSERT INTO users (id, email) VALUES (1, 'a@example.com')")
        c.exec_driver_sql("INSERT INTO targets (id, name) VALUES (1, 'みるく')")
        with Operations.context(MigrationContext.configure(c)):
            mig.upgrade()
        insp = sa.inspect(c)
        cols = {x["name"]: x["nullable"] for x in insp.get_columns("users") + insp.get_columns("targets")}
        assert {k: cols[k] for k in ("is_guest", "guest_key_hash", "expires_at", "guest_bytes")} == {
            "is_guest": False, "guest_key_hash": True, "expires_at": True, "guest_bytes": False}
        assert c.exec_driver_sql("SELECT is_guest, guest_key_hash FROM users").one() == (0, None)
        assert c.exec_driver_sql("SELECT expires_at, guest_bytes FROM targets").one() == (None, 0)
        assert {i["name"]: i["unique"] for i in insp.get_indexes("users")}["ix_users_guest_key_hash"]
    with eng.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            mig.downgrade()
        insp = sa.inspect(c)
        assert [x["name"] for x in insp.get_columns("users")] == ["id", "email"]
        assert [x["name"] for x in insp.get_columns("targets")] == ["id", "name"]
