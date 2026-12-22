"""外部ログイン Google・Discord・X（2026-11-24 設計案 v13）。提供元への要求は差し替える。"""
from urllib.parse import parse_qs, urlparse

from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from app.config import settings
from app.main import app
from app.middleware.rate_limit import _fallback_store
from app.models.billing import AuthIdentity
from app.models.user import User
from app.routers.oauth import OAUTH_STATE_COOKIE_NAME
from app.services import oauth

PROFILES = {}


@pytest.fixture
def prov(monkeypatch):
    _fallback_store.clear()
    for k, v in {"GOOGLE_CLIENT_ID": "gid", "GOOGLE_CLIENT_SECRET": "gs", "X_CLIENT_ID": "xid", "X_CLIENT_SECRET": "xs",
                 "DISCORD_CLIENT_ID": "did", "DISCORD_CLIENT_SECRET": "ds", "DISCORD_LOGIN_ENABLED": True,
                 "OAUTH_REDIRECT_BASE": "https://pon.example"}.items():
        monkeypatch.setattr(settings, k, v)
    monkeypatch.setattr("app.middleware.rate_limit._get_redis", _none)
    calls = []

    async def post(url, data, auth=None):
        calls.append(("post", url, data, auth))
        return (200, {"access_token": "tok-" + data["code"]}) if data["code"] != "bad" else (400, {})

    async def get(url, token):
        return 200, PROFILES[token.removeprefix("tok-")]
    monkeypatch.setattr(oauth, "_post", post)
    monkeypatch.setattr(oauth, "_get", get)
    yield calls
    _fallback_store.clear()


async def _none():
    return None


async def _flow(client, p, code, **q):
    r = await client.get(f"/api/auth/oauth/{p}/start", params=q, follow_redirects=False)
    assert r.status_code == 302, r.text
    u = urlparse(r.headers["location"])
    qs = parse_qs(u.query)
    assert qs["code_challenge_method"] == ["S256"] and qs["redirect_uri"] == [f"https://pon.example/api/auth/oauth/{p}/callback"]
    cb = await client.get(f"/api/auth/oauth/{p}/callback", params={"code": code, "state": qs["state"][0]}, follow_redirects=False)
    return cb, qs["state"][0]


async def test_off_404(client):
    assert (await client.get("/api/auth/oauth/google/start", follow_redirects=False)).status_code == 404
    assert (await client.get("/api/features")).json()["oauth"] == {"google": False, "discord": False, "x": False}


async def test_google_creates_then_logs_in(client, db_session, prov):
    PROFILES["g1"] = {"sub": "G-1", "email": "new@example.com", "email_verified": True, "name": "新しい人"}
    cb, state = await _flow(client, "google", "g1", next="/plan", agree_terms="true")
    assert cb.status_code == 302 and cb.headers["location"] == "https://pon.example/plan" and "access_token" in cb.cookies
    u = (await db_session.execute(select(User).where(User.email == "new@example.com"))).scalars().one()
    assert u.password_hash.startswith("!") and u.email_verified_at is not None
    # PKCE の verifier を送っている
    assert prov[-1][2]["code_verifier"] and prov[-1][2]["client_secret"] == "gs"
    # 同じ state は 2 回使えない
    again = await client.get("/api/auth/oauth/google/callback", params={"code": "g1", "state": state}, follow_redirects=False)
    assert again.headers["location"].endswith("/login?oauth=expired")
    cb2, _ = await _flow(client, "google", "g1")
    assert cb2.headers["location"] == "https://pon.example/p"
    assert (await db_session.scalar(select(User.id).where(User.email == "new@example.com"))) == u.id


async def test_same_email_existing_account_stops(client, test_user, prov):
    PROFILES["d1"] = {"id": "D-1", "email": test_user.email, "verified": True, "username": "x"}
    cb, _ = await _flow(client, "discord", "d1")
    assert cb.headers["location"].endswith("/login?oauth=exists")


async def test_x_basic_auth_and_no_email_flow(client, db_session, prov, monkeypatch):
    sent = []
    monkeypatch.setattr("app.services.email.send_verify_email", lambda to, code, m: sent.append((to, code)) or True)
    PROFILES["x1"] = {"data": {"id": "X-1", "name": "えっくす"}}
    cb, _ = await _flow(client, "x", "x1", agree_terms="true")
    assert prov[-1][3] == ("xid", "xs")  # X は Basic 認証
    loc = cb.headers["location"]
    assert "/signup/email?pending=" in loc and "access_token" not in cb.cookies
    pend = parse_qs(urlparse(loc).query)["pending"][0]
    assert (await db_session.execute(select(AuthIdentity))).first() is None  # まだ作らない
    r = await client.post("/api/auth/oauth/pending/email", json={"pending": pend, "email": "x@example.com"})
    key = r.json()["pending"]
    bad = await client.post("/api/auth/oauth/pending/verify", json={"pending": key, "code": "000000" if sent[-1][1] != "000000" else "111111"})
    assert bad.status_code == 400
    ok = await client.post("/api/auth/oauth/pending/verify", json={"pending": key, "code": sent[-1][1]})
    assert ok.status_code == 200 and ok.json()["user"]["email"] == "x@example.com"
    ident = (await db_session.execute(select(AuthIdentity))).scalars().one()
    assert ident.provider == "x" and ident.subject == "X-1"


async def test_link_and_unlink_rules(client, test_user, test_user_token, db_session, prov):
    PROFILES["g2"] = {"sub": "G-2", "email": "other@example.com", "email_verified": True}
    client.cookies.set("access_token", test_user_token)
    cb, _ = await _flow(client, "google", "g2", mode="link")
    assert cb.headers["location"].endswith("/security?oauth=linked")
    h = {"Authorization": f"Bearer {test_user_token}"}
    items = (await client.get("/api/auth/identities", headers=h)).json()["items"]
    assert items == [{"provider": "google", "email": "other@example.com", "removable": True}]
    assert (await client.delete("/api/auth/identities/google", headers=h)).json()["items"] == []
    # 外部ログインで始めた人は外せない
    client.cookies.clear()
    PROFILES["g3"] = {"sub": "G-3", "email": "ext@example.com", "email_verified": True}
    cb, _ = await _flow(client, "google", "g3", agree_terms="true")
    ext = (await db_session.execute(select(User).where(User.email == "ext@example.com"))).scalars().one()
    from app.utils.security import create_access_token
    h2 = {"Authorization": f"Bearer {create_access_token({'sub': ext.id})}"}
    assert (await client.delete("/api/auth/identities/google", headers=h2)).status_code == 400
    # パスワードは無いのでパスワードのログインは通らない
    assert (await client.post("/api/auth/login", json={"email": "ext@example.com", "password": ext.password_hash})).status_code == 401


async def test_x_paused(client, prov, monkeypatch):
    monkeypatch.setattr(settings, "X_LOGIN_PAUSED", True)
    r = await client.get("/api/auth/oauth/x/start", follow_redirects=False)
    assert r.headers["location"].endswith("/login?oauth=x_paused")


async def test_discord_reads_site_secrets(monkeypatch):
    from app.services import site_secrets
    monkeypatch.setattr(settings, "DISCORD_LOGIN_ENABLED", True)
    monkeypatch.setattr(settings, "DISCORD_CLIENT_ID", "")
    monkeypatch.setattr(settings, "DISCORD_CLIENT_SECRET", "")
    monkeypatch.setitem(site_secrets._cache, "discord_client_id", "from-admin")
    monkeypatch.setitem(site_secrets._cache, "discord_client_secret", "s")
    assert oauth.enabled("discord") and oauth.creds("discord")[0] == "from-admin"
    monkeypatch.setattr(settings, "DISCORD_LOGIN_ENABLED", False)
    assert not oauth.enabled("discord")


def _state_set_cookie_headers(resp) -> list[str]:
    return [h for h in resp.headers.get_list("set-cookie") if h.startswith(f"{OAUTH_STATE_COOKIE_NAME}=")]


async def test_oauth_start_sets_bound_cookie_and_callback_clears_it(client, prov, monkeypatch):
    PROFILES["c1"] = {"sub": "G-C1", "email": "cookie@example.com", "email_verified": True}
    start = await client.get("/api/auth/oauth/google/start", params={"mode": "login", "agree_terms": "true"}, follow_redirects=False)
    assert start.status_code == 302
    set_cookies = _state_set_cookie_headers(start)
    assert len(set_cookies) == 1
    header = set_cookies[0]
    assert "HttpOnly" in header
    assert "SameSite=lax" in header
    assert "Path=/api/auth/oauth" in header
    assert "Max-Age=600" in header
    assert OAUTH_STATE_COOKIE_NAME in start.cookies

    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]
    cb = await client.get("/api/auth/oauth/google/callback", params={"code": "c1", "state": state}, follow_redirects=False)
    assert cb.status_code == 302 and "access_token" in cb.cookies
    cleared = _state_set_cookie_headers(cb)
    assert len(cleared) == 1 and "Max-Age=0" in cleared[0]

    # provider が error を返した場合と期限切れ state でも cookie を消す
    start_err = await client.get("/api/auth/oauth/google/start", params={"mode": "login"}, follow_redirects=False)
    state_err = parse_qs(urlparse(start_err.headers["location"]).query)["state"][0]
    cb_err = await client.get("/api/auth/oauth/google/callback", params={"error": "access_denied", "state": state_err}, follow_redirects=False)
    assert cb_err.headers["location"].endswith("/login?oauth=cancelled")
    assert any("Max-Age=0" in h for h in _state_set_cookie_headers(cb_err))

    cb_exp = await client.get("/api/auth/oauth/google/callback", params={"code": "c1", "state": "nonexistent"}, follow_redirects=False)
    assert cb_exp.headers["location"].endswith("/login?oauth=expired")
    assert any("Max-Age=0" in h for h in _state_set_cookie_headers(cb_exp))

    # production 環境では Secure 属性を付ける
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    start_prod = await client.get("/api/auth/oauth/google/start", params={"mode": "login"}, follow_redirects=False)
    assert "Secure" in _state_set_cookie_headers(start_prod)[0]


async def test_oauth_login_rejects_cross_session_and_mismatched_cookie(client, db_session, prov):
    PROFILES["csrf-login"] = {"sub": "G-CSRF-1", "email": "alice@example.com", "email_verified": True}
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client_a, \
            AsyncClient(transport=transport, base_url="http://test") as client_b:
        start_login = await client_a.get("/api/auth/oauth/google/start", params={"mode": "login", "agree_terms": "true"}, follow_redirects=False)
        login_state = parse_qs(urlparse(start_login.headers["location"]).query)["state"][0]

        # 別ブラウザ（cookie なし）からの callback は拒否される
        cb_login = await client_b.get("/api/auth/oauth/google/callback", params={"code": "csrf-login", "state": login_state}, follow_redirects=False)
        assert cb_login.status_code == 302
        assert cb_login.headers["location"].endswith("/login?oauth=expired")
        assert "access_token" not in cb_login.cookies
        assert prov == []

    # 不一致の cookie でも拒否され、cookie は消される
    start2 = await client.get("/api/auth/oauth/google/start", params={"mode": "login", "agree_terms": "true"}, follow_redirects=False)
    state2 = parse_qs(urlparse(start2.headers["location"]).query)["state"][0]
    client.cookies.set(OAUTH_STATE_COOKIE_NAME, "wrong-nonce", path="/api/auth/oauth")
    cb2 = await client.get("/api/auth/oauth/google/callback", params={"code": "csrf-login", "state": state2}, follow_redirects=False)
    assert cb2.headers["location"].endswith("/login?oauth=expired")
    assert "access_token" not in cb2.cookies
    assert any("Max-Age=0" in h for h in _state_set_cookie_headers(cb2))
    assert prov == []
    assert (await db_session.execute(select(User).where(User.email == "alice@example.com"))).first() is None


async def test_oauth_link_rejects_cross_session_and_mismatched_user(
    client, db_session, test_user, test_user_token, test_other_user, test_other_user_token, prov
):
    PROFILES["csrf-link"] = {"sub": "G-CSRF-LINK", "email": "linked-b@example.com", "email_verified": True}
    transport = ASGITransport(app=app)

    # 1. 別ブラウザからの link callback（cookie なし）を拒否
    async with AsyncClient(transport=transport, base_url="http://test") as client_a, \
            AsyncClient(transport=transport, base_url="http://test") as client_b:
        client_a.cookies.set("access_token", test_user_token)
        client_b.cookies.set("access_token", test_other_user_token)
        start_link = await client_a.get("/api/auth/oauth/google/start", params={"mode": "link"}, follow_redirects=False)
        link_state = parse_qs(urlparse(start_link.headers["location"]).query)["state"][0]

        cb_link = await client_b.get("/api/auth/oauth/google/callback", params={"code": "csrf-link", "state": link_state}, follow_redirects=False)
        assert cb_link.status_code == 302
        assert cb_link.headers["location"].endswith("/security?oauth=expired")
        assert not cb_link.headers.get("location", "").endswith("/security?oauth=linked")
        assert prov == []

    # 2. 同じブラウザでもログインユーザーが別人に切り替わっていれば拒否
    client.cookies.clear()
    client.cookies.set("access_token", test_user_token)
    start_switch = await client.get("/api/auth/oauth/google/start", params={"mode": "link"}, follow_redirects=False)
    switch_state = parse_qs(urlparse(start_switch.headers["location"]).query)["state"][0]
    client.cookies.set("access_token", test_other_user_token)
    cb_switch = await client.get("/api/auth/oauth/google/callback", params={"code": "csrf-link", "state": switch_state}, follow_redirects=False)
    assert cb_switch.headers["location"].endswith("/security?oauth=expired")
    assert prov == []

    # 3. 同じブラウザでもログアウトしていれば拒否
    client.cookies.clear()
    client.cookies.set("access_token", test_user_token)
    start_anon = await client.get("/api/auth/oauth/google/start", params={"mode": "link"}, follow_redirects=False)
    anon_state = parse_qs(urlparse(start_anon.headers["location"]).query)["state"][0]
    client.cookies.delete("access_token")
    cb_anon = await client.get("/api/auth/oauth/google/callback", params={"code": "csrf-link", "state": anon_state}, follow_redirects=False)
    assert cb_anon.headers["location"].endswith("/security?oauth=expired")
    assert prov == []

    assert (await db_session.execute(select(AuthIdentity).where(AuthIdentity.subject == "G-CSRF-LINK"))).first() is None

