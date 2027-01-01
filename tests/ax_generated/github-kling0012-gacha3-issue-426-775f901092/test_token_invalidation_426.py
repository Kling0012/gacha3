"""パスワードの再設定・変更・パスキーだけへの切替えの後、前のログインのトークンを使えなくする（#426）。

対象の入口:
- `app.routers.auth.get_current_user`
- `app.routers.auth.refresh_token`
- `app.routers.auth.reset_password`
- `app.routers.admin.change_user_password`
- `app.routers.passkeys.disable_password`

版を持たない修正前のトークンを例外として受け付ける猶予は置かない（PR #474 の却下理由）。
ログアウトで版を上げるかは任意なので、ここでは試さない。
"""
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.main import app
from app.models.billing import WebAuthnCredential
from app.models.password_reset import PasswordResetToken
from app.models.user import User
from app.utils.security import hash_password


OLD_PASSWORD = "example-old-password"
NEW_PASSWORD = "example-new-password"
ADMIN_PASSWORD = "example-admin-password"


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    """Redis や IP レート制限に触らずにログイン・再設定を試せるようにする。"""
    from app.middleware import rate_limit as rl

    async def _allow(*args, **kwargs):
        return None

    async def _no_redis():
        return None

    monkeypatch.setattr(rl, "check_rate_limit", _allow)
    monkeypatch.setattr(rl, "_get_redis", _no_redis)


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _bare_client() -> AsyncClient:
    """cookie を持たない別の口。古いトークンだけを送る時に使う。"""
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _login(client: AsyncClient, email: str, password: str):
    resp = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp


async def _issue_reset_code(db_session, user: User, code: str = "123456") -> None:
    db_session.add(PasswordResetToken(
        token=code,
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
    ))
    await db_session.commit()


async def _make_user(
    db_session, email: str, password: str, site_role: str = "normal"
) -> User:
    user = User(
        email=email,
        password_hash=hash_password(password),
        username=email.split("@")[0],
        is_active=True,
        site_role=site_role,
    )
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    return user


async def _reset_password(client: AsyncClient, db_session, user: User) -> None:
    """メールを送らず、有効な再設定コードを直接作って再設定する。"""
    code = "123456"
    await _issue_reset_code(db_session, user, code)
    resp = await client.post(
        "/api/auth/reset-password",
        json={"email": user.email, "code": code, "new_password": NEW_PASSWORD},
    )
    assert resp.status_code == 200, resp.text


def _legacy_access_token(user_id: int) -> str:
    """修正前に発行されていた形（版を持たない）の access token。"""
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
        "type": "access",
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def _legacy_refresh_token(user_id: int) -> str:
    """修正前に発行されていた形（版を持たない）の refresh token。"""
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + timedelta(days=7),
        "type": "refresh",
        "jti": "example-legacy-jti",
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


async def test_refresh_rejects_old_cookie_after_password_reset(client, db_session):
    """再設定の前に取った更新用 Cookie は、再設定の後は /refresh で 401。"""
    user = await _make_user(db_session, "example-user@example.com", OLD_PASSWORD)
    login_resp = await _login(client, user.email, OLD_PASSWORD)
    old_refresh = login_resp.cookies.get("refresh_token")
    assert old_refresh

    await _reset_password(client, db_session, user)

    async with _bare_client() as old:
        resp = await old.post("/api/auth/refresh", cookies={"refresh_token": old_refresh})
    assert resp.status_code == 401, resp.text


async def test_me_rejects_old_access_token_cookie_after_password_reset(client, db_session):
    """再設定の前に取った access token の Cookie は、再設定の後は /me で 401。"""
    user = await _make_user(db_session, "example-user@example.com", OLD_PASSWORD)
    login_resp = await _login(client, user.email, OLD_PASSWORD)
    old_access = login_resp.json()["access_token"]

    await _reset_password(client, db_session, user)

    async with _bare_client() as old:
        resp = await old.get("/api/auth/me", cookies={"access_token": old_access})
    assert resp.status_code == 401, resp.text


async def test_new_login_after_password_reset_still_works(client, db_session):
    """再設定の後に新しいパスワードでログインした人は、今まで通り /me を使える。"""
    user = await _make_user(db_session, "example-user@example.com", OLD_PASSWORD)
    await _reset_password(client, db_session, user)

    login_resp = await _login(client, user.email, NEW_PASSWORD)

    async with _bare_client() as fresh:
        resp = await fresh.get("/api/auth/me", headers=_bearer(login_resp.json()["access_token"]))
    assert resp.status_code == 200, resp.text
    assert resp.json()["user"]["id"] == user.id


async def test_refresh_rejects_old_cookie_after_admin_password_change(
    client, db_session
):
    """サイト管理からパスワードを変えたら、前の更新用 Cookie は /refresh で 401。"""
    user = await _make_user(db_session, "example-user@example.com", OLD_PASSWORD)
    admin = await _make_user(
        db_session, "example-admin@example.com", ADMIN_PASSWORD, site_role="super_admin"
    )
    login_resp = await _login(client, user.email, OLD_PASSWORD)
    old_refresh = login_resp.cookies.get("refresh_token")
    assert old_refresh

    async with _bare_client() as admin_client:
        admin_resp = await _login(admin_client, admin.email, ADMIN_PASSWORD)
        changed = await admin_client.patch(
            f"/api/auth/admin/users/{user.id}/password",
            json={"new_password": "example-admin-new-password"},
            headers=_bearer(admin_resp.json()["access_token"]),
        )
        assert changed.status_code == 200, changed.text

    async with _bare_client() as old:
        resp = await old.post("/api/auth/refresh", cookies={"refresh_token": old_refresh})
    assert resp.status_code == 401, resp.text


async def test_me_rejects_old_access_token_after_admin_password_change(
    client, db_session
):
    """サイト管理からパスワードを変えたら、前の access token は /me で 401。"""
    user = await _make_user(db_session, "example-user@example.com", OLD_PASSWORD)
    admin = await _make_user(
        db_session, "example-admin@example.com", ADMIN_PASSWORD, site_role="super_admin"
    )
    login_resp = await _login(client, user.email, OLD_PASSWORD)
    old_access = login_resp.json()["access_token"]

    async with _bare_client() as admin_client:
        admin_resp = await _login(admin_client, admin.email, ADMIN_PASSWORD)
        changed = await admin_client.patch(
            f"/api/auth/admin/users/{user.id}/password",
            json={"new_password": "example-admin-new-password"},
            headers=_bearer(admin_resp.json()["access_token"]),
        )
        assert changed.status_code == 200, changed.text

    async with _bare_client() as old:
        resp = await old.get("/api/auth/me", headers=_bearer(old_access))
    assert resp.status_code == 401, resp.text


async def test_refresh_rejects_old_cookie_after_password_disabled(
    client, db_session, monkeypatch
):
    """パスキーだけにしてパスワードを止めたら、前の更新用 Cookie は /refresh で 401。"""
    monkeypatch.setattr(settings, "WEBAUTHN_RP_ID", "localhost")
    user = await _make_user(db_session, "example-user@example.com", OLD_PASSWORD)
    login_resp = await _login(client, user.email, OLD_PASSWORD)
    old_refresh = login_resp.cookies.get("refresh_token")
    assert old_refresh

    db_session.add(WebAuthnCredential(
        user_id=user.id,
        credential_id="example-credential-id",
        public_key=b"example-public-key",
        name="example passkey",
    ))
    await db_session.commit()
    disabled = await client.delete(
        "/api/auth/password", headers=_bearer(login_resp.json()["access_token"])
    )
    assert disabled.status_code == 200, disabled.text

    async with _bare_client() as old:
        resp = await old.post("/api/auth/refresh", cookies={"refresh_token": old_refresh})
    assert resp.status_code == 401, resp.text


async def test_me_rejects_old_access_token_cookie_after_password_disabled(
    client, db_session, monkeypatch
):
    """パスキーだけにしてパスワードを止めたら、前の access token の Cookie は /me で 401。"""
    monkeypatch.setattr(settings, "WEBAUTHN_RP_ID", "localhost")
    user = await _make_user(db_session, "example-user@example.com", OLD_PASSWORD)
    login_resp = await _login(client, user.email, OLD_PASSWORD)
    old_access = login_resp.json()["access_token"]

    db_session.add(WebAuthnCredential(
        user_id=user.id,
        credential_id="example-credential-id",
        public_key=b"example-public-key",
        name="example passkey",
    ))
    await db_session.commit()
    disabled = await client.delete(
        "/api/auth/password", headers=_bearer(login_resp.json()["access_token"])
    )
    assert disabled.status_code == 200, disabled.text

    async with _bare_client() as old:
        resp = await old.get("/api/auth/me", cookies={"access_token": old_access})
    assert resp.status_code == 401, resp.text


async def test_me_rejects_legacy_access_token_without_version(client, db_session):
    """版を持たない（修正前に出た）access token は、有効な署名でも /me で 401。"""
    user = await _make_user(db_session, "example-user@example.com", OLD_PASSWORD)
    token = _legacy_access_token(user.id)

    async with _bare_client() as old:
        resp = await old.get("/api/auth/me", headers=_bearer(token))
    assert resp.status_code == 401, resp.text


async def test_refresh_rejects_legacy_refresh_token_without_version(client, db_session):
    """版を持たない（修正前に出た）refresh token は、有効な署名でも /refresh で 401。"""
    user = await _make_user(db_session, "example-user@example.com", OLD_PASSWORD)
    token = _legacy_refresh_token(user.id)

    async with _bare_client() as old:
        resp = await old.post("/api/auth/refresh", cookies={"refresh_token": token})
    assert resp.status_code == 401, resp.text
