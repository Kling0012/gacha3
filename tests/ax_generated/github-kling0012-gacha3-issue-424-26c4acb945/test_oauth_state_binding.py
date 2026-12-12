"""外部ログインの state を始めた端末の Cookie に結び付ける（issue 424）。

start が短い寿命の HttpOnly・SameSite=Lax の Cookie を渡し、callback はそれを確かめる。
連携（mode=link）の callback は、今ログインしている人が始めた人と同じかも確かめる。
"""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import select

from app.config import settings
from app.models.billing import AuthIdentity
from app.models.user import User
from app.services import oauth

PROFILES = {}
AUTH_COOKIES = {"access_token", "refresh_token", "auth_hint"}


async def _no_redis():
    return None


@pytest.fixture(autouse=True)
def clear_rate_limits():
    from app.middleware.rate_limit import _fallback_store

    _fallback_store.clear()


@pytest.fixture
def prov(monkeypatch):
    for key, value in {
        "GOOGLE_CLIENT_ID": "gid",
        "GOOGLE_CLIENT_SECRET": "example-google-secret",
        "OAUTH_REDIRECT_BASE": "https://pon.example",
    }.items():
        monkeypatch.setattr(settings, key, value)
    monkeypatch.setattr("app.middleware.rate_limit._get_redis", _no_redis)

    async def post(url, data, auth=None):
        if data["code"] == "bad":
            return 400, {}
        return 200, {"access_token": "tok-" + data["code"]}

    async def get(url, token):
        return 200, PROFILES[token.removeprefix("tok-")]

    monkeypatch.setattr(oauth, "_post", post)
    monkeypatch.setattr(oauth, "_get", get)


def _link_profile():
    return {"sub": "G-1", "email": "linked@example.com", "email_verified": True}


def _login_profile():
    return {"sub": "G-1", "email": "new@example.com", "email_verified": True, "name": "新しい人"}


async def _start(client, mode="login", **params):
    response = await client.get(
        "/api/auth/oauth/google/start",
        params={"mode": mode, **params},
        follow_redirects=False,
    )
    assert response.status_code == 302, response.text
    return response


async def _callback(client, code, state):
    response = await client.get(
        "/api/auth/oauth/google/callback",
        params={"code": code, "state": state},
        follow_redirects=False,
    )
    assert response.status_code == 302, response.text
    return response


def _state_of(response):
    return parse_qs(urlparse(response.headers["location"]).query)["state"][0]


def _state_cookies(response):
    """start が新しく渡す Cookie（認証の Cookie を除く）を返す。"""
    cookies = {}
    for header in response.headers.get_list("set-cookie"):
        jar = SimpleCookie()
        jar.load(header)
        for name, morsel in jar.items():
            if name not in AUTH_COOKIES and morsel.value and morsel["max-age"] != "0":
                cookies[name] = morsel
    return cookies


def _only_state_cookie(response):
    cookies = _state_cookies(response)
    assert len(cookies) == 1, response.headers.get_list("set-cookie")
    return next(iter(cookies.items()))


def _state_cookie_name(response):
    return next(iter(_state_cookies(response)), None)


def _lifetime_seconds(morsel):
    if morsel["max-age"]:
        return int(morsel["max-age"])
    if morsel["expires"]:
        return (parsedate_to_datetime(morsel["expires"]) - datetime.now(timezone.utc)).total_seconds()
    return 0


def _assert_oauth_expired(response):
    location = response.headers["location"]
    parsed = urlparse(location)
    assert parsed.path in {"/login", "/security"}, location
    assert parse_qs(parsed.query).get("oauth") == ["expired"], location


async def _identities(db_session):
    return (await db_session.scalars(select(AuthIdentity))).all()


@pytest.mark.parametrize("mode", ["login", "link"])
async def test_start_sets_short_lived_httponly_samesite_cookie(client, test_user_token, prov, mode):
    if mode == "link":
        client.cookies.set("access_token", test_user_token)

    response = await _start(client, mode=mode)

    _, morsel = _only_state_cookie(response)
    assert morsel.value
    assert morsel["httponly"] is True
    assert morsel["samesite"].lower() == "lax"
    assert 0 < _lifetime_seconds(morsel) <= 600


async def test_link_callback_without_state_cookie_returns_expired_without_creating_identity(
    client, db_session, test_user_token, prov
):
    PROFILES["g1"] = _link_profile()
    client.cookies.set("access_token", test_user_token)
    response = await _start(client, mode="link")
    state = _state_of(response)
    client.cookies.clear()  # 別の端末（Cookie が無い）

    callback = await _callback(client, "g1", state)

    _assert_oauth_expired(callback)
    assert not await _identities(db_session)


async def test_link_callback_with_wrong_state_cookie_returns_expired_without_creating_identity(
    client, db_session, test_user_token, prov
):
    PROFILES["g1"] = _link_profile()
    client.cookies.set("access_token", test_user_token)
    response = await _start(client, mode="link")
    state = _state_of(response)
    name = _state_cookie_name(response)
    client.cookies.clear()
    client.cookies.set("access_token", test_user_token)
    if name:
        client.cookies.set(name, "example-wrong-state")

    callback = await _callback(client, "g1", state)

    _assert_oauth_expired(callback)
    assert not await _identities(db_session)


async def test_link_callback_with_cookie_of_other_start_returns_expired_without_creating_identity(
    client, db_session, test_user_token, prov
):
    PROFILES["g1"] = _link_profile()
    client.cookies.set("access_token", test_user_token)
    first = await _start(client, mode="link")
    first_state = _state_of(first)
    await _start(client, mode="link")  # 2 回目の start が Cookie を新しい値に置き換える

    callback = await _callback(client, "g1", first_state)

    _assert_oauth_expired(callback)
    assert not await _identities(db_session)


async def test_link_callback_same_browser_links_identity(client, db_session, test_user, test_user_token, prov):
    PROFILES["g1"] = _link_profile()
    client.cookies.set("access_token", test_user_token)
    response = await _start(client, mode="link")

    callback = await _callback(client, "g1", _state_of(response))

    assert callback.headers["location"].endswith("/security?oauth=linked")
    identities = await _identities(db_session)
    assert len(identities) == 1
    assert identities[0].user_id == test_user.id
    assert identities[0].subject == "G-1"


async def test_link_callback_as_another_logged_in_user_returns_expired_without_creating_identity(
    client, db_session, test_user_token, test_other_user_token, prov
):
    PROFILES["g1"] = _link_profile()
    client.cookies.set("access_token", test_user_token)
    response = await _start(client, mode="link")
    state = _state_of(response)
    client.cookies.set("access_token", test_other_user_token)  # 同じ端末で別人がログインしている

    callback = await _callback(client, "g1", state)

    _assert_oauth_expired(callback)
    assert not await _identities(db_session)


async def test_link_callback_without_login_returns_expired_without_creating_identity(
    client, db_session, test_user_token, prov
):
    PROFILES["g1"] = _link_profile()
    client.cookies.set("access_token", test_user_token)
    response = await _start(client, mode="link")
    state = _state_of(response)
    client.cookies.delete("access_token")  # Cookie は残っているがログインしていない

    callback = await _callback(client, "g1", state)

    _assert_oauth_expired(callback)
    assert not await _identities(db_session)


async def test_login_callback_without_state_cookie_returns_expired_without_logging_in_or_creating_user(
    client, db_session, prov
):
    PROFILES["g1"] = _login_profile()
    response = await _start(client, mode="login", agree_terms="true", next="/plan")
    state = _state_of(response)
    client.cookies.clear()  # 別の端末（Cookie が無い）

    callback = await _callback(client, "g1", state)

    _assert_oauth_expired(callback)
    assert "access_token" not in callback.cookies
    assert (await db_session.scalars(select(User).where(User.email == "new@example.com"))).first() is None


async def test_login_callback_with_wrong_state_cookie_returns_expired_without_logging_in_or_creating_user(
    client, db_session, prov
):
    PROFILES["g1"] = _login_profile()
    response = await _start(client, mode="login", agree_terms="true", next="/plan")
    state = _state_of(response)
    name = _state_cookie_name(response)
    client.cookies.clear()
    if name:
        client.cookies.set(name, "example-wrong-state")

    callback = await _callback(client, "g1", state)

    _assert_oauth_expired(callback)
    assert "access_token" not in callback.cookies
    assert (await db_session.scalars(select(User).where(User.email == "new@example.com"))).first() is None


async def test_login_callback_same_browser_logs_in(client, db_session, prov):
    PROFILES["g1"] = _login_profile()
    response = await _start(client, mode="login", agree_terms="true", next="/plan")

    callback = await _callback(client, "g1", _state_of(response))

    assert callback.headers["location"] == "https://pon.example/plan"
    assert "access_token" in callback.cookies
    assert (await db_session.scalars(select(User).where(User.email == "new@example.com"))).first() is not None
