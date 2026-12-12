"""パスワードの再設定・変更・パスキーだけへの切替の後、前のトークンを使えなくする。

受け入れの例（依頼より）:
- 再設定の後、古い更新用 Cookie の /api/auth/refresh と古いアクセストークンの /api/auth/me は 401。
- 新しくログインした方は今まで通り使える。

してはいけないこと:
- 古い更新用トークンで新しいアクセストークンを配らない。
- 関係ない人のトークンまで失効させない。
- 失敗した再設定で既存のログインを切らない。

トークンの版の持ち方（整数か時刻か）には触れず、公開の口だけで確かめる。
"""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.billing import WebAuthnCredential
from app.models.password_reset import PasswordResetToken
from app.models.user import User

RESET_CODE = "example-reset-code"
NEW_PASSWORD = "example-new-password-123"
ADMIN_PASSWORD = "example-admin-set-password"


async def _next_second() -> None:
    """秒までの時刻で比べる実装でも「前」と「後」が分かれるようにする。"""
    await asyncio.sleep(1.05)


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _refresh_cookie(token: str) -> dict[str, str]:
    return {"Cookie": f"refresh_token={token}"}


async def _login(client: AsyncClient, email: str, password: str) -> tuple[str, str]:
    response = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    refresh = response.cookies.get("refresh_token")
    assert refresh, "ログインで更新用の Cookie が配られる"
    return response.json()["access_token"], refresh


async def _issue_reset_code(db_session: AsyncSession, user: User) -> PasswordResetToken:
    reset_token = PasswordResetToken(
        token=RESET_CODE,
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
    )
    db_session.add(reset_token)
    await db_session.commit()
    return reset_token


async def _reset_password(client: AsyncClient, user: User, password: str = NEW_PASSWORD):
    return await client.post(
        "/api/auth/reset-password",
        json={"email": user.email, "code": RESET_CODE, "new_password": password},
    )


async def _add_passkey(db_session: AsyncSession, user: User) -> None:
    db_session.add(
        WebAuthnCredential(
            user_id=user.id,
            credential_id="example-credential-id",
            public_key=b"example-public-key",
            sign_count=0,
            name="example-key",
        )
    )
    await db_session.commit()


@pytest.mark.asyncio
async def test_reset_password_rejects_refresh_token_issued_before_reset(
    client: AsyncClient, test_user: User, db_session: AsyncSession
):
    """再設定の後、前のログインの更新用 Cookie は 401。"""
    _, old_refresh = await _login(client, test_user.email, "password123")
    await _issue_reset_code(db_session, test_user)
    await _next_second()

    assert (await _reset_password(client, test_user)).status_code == 200

    client.cookies.clear()
    response = await client.post("/api/auth/refresh", headers=_refresh_cookie(old_refresh))
    assert response.status_code == 401, response.text


@pytest.mark.asyncio
async def test_reset_password_rejects_access_token_issued_before_reset(
    client: AsyncClient, test_user: User, db_session: AsyncSession
):
    """再設定の後、前のログインのアクセストークンは 401。"""
    old_access, _ = await _login(client, test_user.email, "password123")
    await _issue_reset_code(db_session, test_user)
    await _next_second()

    assert (await _reset_password(client, test_user)).status_code == 200

    client.cookies.clear()
    response = await client.get("/api/auth/me", headers=_bearer(old_access))
    assert response.status_code == 401, response.text


@pytest.mark.asyncio
async def test_reset_password_rejected_refresh_does_not_issue_new_access_token(
    client: AsyncClient, test_user: User, db_session: AsyncSession
):
    """古い更新用 Cookie の 401 では、新しいアクセストークンを配らない。"""
    _, old_refresh = await _login(client, test_user.email, "password123")
    await _issue_reset_code(db_session, test_user)
    await _next_second()
    assert (await _reset_password(client, test_user)).status_code == 200

    client.cookies.clear()
    response = await client.post("/api/auth/refresh", headers=_refresh_cookie(old_refresh))

    assert response.status_code == 401
    assert "access_token" not in response.json()
    assert response.cookies.get("access_token") is None


@pytest.mark.asyncio
async def test_reset_password_auto_login_access_token_is_accepted(
    client: AsyncClient, test_user: User, db_session: AsyncSession
):
    """再設定の応答が配る新しいアクセストークンは、そのまま使える。"""
    await _login(client, test_user.email, "password123")
    await _issue_reset_code(db_session, test_user)
    await _next_second()

    reset = await _reset_password(client, test_user)
    assert reset.status_code == 200, reset.text

    response = await client.get("/api/auth/me", headers=_bearer(reset.json()["access_token"]))
    assert response.status_code == 200, response.text


@pytest.mark.asyncio
async def test_login_after_reset_password_is_accepted(
    client: AsyncClient, test_user: User, db_session: AsyncSession
):
    """再設定の後にログインし直した人は、アクセスも更新も今まで通り使える。"""
    await _login(client, test_user.email, "password123")
    await _issue_reset_code(db_session, test_user)
    await _next_second()
    assert (await _reset_password(client, test_user)).status_code == 200

    new_access, new_refresh = await _login(client, test_user.email, NEW_PASSWORD)

    assert (await client.get("/api/auth/me", headers=_bearer(new_access))).status_code == 200
    client.cookies.clear()
    refreshed = await client.post("/api/auth/refresh", headers=_refresh_cookie(new_refresh))
    assert refreshed.status_code == 200, refreshed.text


@pytest.mark.asyncio
async def test_admin_password_change_rejects_refresh_token_issued_before_change(
    client: AsyncClient, test_user: User, super_admin_user: User
):
    """サイト管理からのパスワード変更の後、前の更新用 Cookie は 401。"""
    _, old_refresh = await _login(client, test_user.email, "password123")
    admin_access, _ = await _login(client, super_admin_user.email, "password123")
    await _next_second()

    changed = await client.patch(
        f"/api/auth/admin/users/{test_user.id}/password",
        json={"new_password": ADMIN_PASSWORD},
        headers=_bearer(admin_access),
    )
    assert changed.status_code == 200, changed.text

    client.cookies.clear()
    response = await client.post("/api/auth/refresh", headers=_refresh_cookie(old_refresh))
    assert response.status_code == 401, response.text


@pytest.mark.asyncio
async def test_admin_password_change_rejects_access_token_issued_before_change(
    client: AsyncClient, test_user: User, super_admin_user: User
):
    """サイト管理からのパスワード変更の後、前のアクセストークンは 401。"""
    old_access, _ = await _login(client, test_user.email, "password123")
    admin_access, _ = await _login(client, super_admin_user.email, "password123")
    await _next_second()

    changed = await client.patch(
        f"/api/auth/admin/users/{test_user.id}/password",
        json={"new_password": ADMIN_PASSWORD},
        headers=_bearer(admin_access),
    )
    assert changed.status_code == 200, changed.text

    client.cookies.clear()
    response = await client.get("/api/auth/me", headers=_bearer(old_access))
    assert response.status_code == 401, response.text


@pytest.mark.asyncio
async def test_login_after_admin_password_change_is_accepted(
    client: AsyncClient, test_user: User, super_admin_user: User
):
    """管理から変更した新しいパスワードでログインし直せば、今まで通り使える。"""
    await _login(client, test_user.email, "password123")
    admin_access, _ = await _login(client, super_admin_user.email, "password123")
    await _next_second()
    changed = await client.patch(
        f"/api/auth/admin/users/{test_user.id}/password",
        json={"new_password": ADMIN_PASSWORD},
        headers=_bearer(admin_access),
    )
    assert changed.status_code == 200, changed.text

    new_access, _ = await _login(client, test_user.email, ADMIN_PASSWORD)

    assert (await client.get("/api/auth/me", headers=_bearer(new_access))).status_code == 200


@pytest.mark.asyncio
async def test_passkey_only_switch_rejects_refresh_token_issued_before_switch(
    client: AsyncClient, test_user: User, db_session: AsyncSession, monkeypatch
):
    """パスキーだけに切り替えた後、前の更新用 Cookie は 401。"""
    monkeypatch.setattr(settings, "WEBAUTHN_RP_ID", "localhost")
    access, old_refresh = await _login(client, test_user.email, "password123")
    await _add_passkey(db_session, test_user)
    await _next_second()

    disabled = await client.delete("/api/auth/password", headers=_bearer(access))
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["password_disabled"] is True

    client.cookies.clear()
    response = await client.post("/api/auth/refresh", headers=_refresh_cookie(old_refresh))
    assert response.status_code == 401, response.text


@pytest.mark.asyncio
async def test_passkey_only_switch_rejects_access_token_issued_before_switch(
    client: AsyncClient, test_user: User, db_session: AsyncSession, monkeypatch
):
    """パスキーだけに切り替えた後、前のアクセストークンは 401。"""
    monkeypatch.setattr(settings, "WEBAUTHN_RP_ID", "localhost")
    old_access, _ = await _login(client, test_user.email, "password123")
    await _add_passkey(db_session, test_user)
    await _next_second()

    disabled = await client.delete("/api/auth/password", headers=_bearer(old_access))
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["password_disabled"] is True

    client.cookies.clear()
    response = await client.get("/api/auth/me", headers=_bearer(old_access))
    assert response.status_code == 401, response.text


@pytest.mark.asyncio
async def test_password_reset_of_another_user_keeps_this_users_tokens_valid(
    client: AsyncClient, test_user: User, test_other_user: User, db_session: AsyncSession
):
    """他の人の再設定では、自分のログインを切らない。"""
    own_access, own_refresh = await _login(client, test_user.email, "password123")
    await _login(client, test_other_user.email, "password123")
    await _issue_reset_code(db_session, test_other_user)
    await _next_second()

    assert (await _reset_password(client, test_other_user)).status_code == 200

    client.cookies.clear()
    assert (await client.get("/api/auth/me", headers=_bearer(own_access))).status_code == 200
    refreshed = await client.post("/api/auth/refresh", headers=_refresh_cookie(own_refresh))
    assert refreshed.status_code == 200, refreshed.text


@pytest.mark.asyncio
async def test_failed_password_reset_keeps_existing_tokens_valid(
    client: AsyncClient, test_user: User, db_session: AsyncSession
):
    """認証コードが違って再設定に失敗しただけなら、前のログインは切らない。"""
    old_access, old_refresh = await _login(client, test_user.email, "password123")
    await _issue_reset_code(db_session, test_user)
    await _next_second()

    failed = await client.post(
        "/api/auth/reset-password",
        json={"email": test_user.email, "code": "example-wrong-code", "new_password": NEW_PASSWORD},
    )
    assert failed.status_code == 400, failed.text

    client.cookies.clear()
    assert (await client.get("/api/auth/me", headers=_bearer(old_access))).status_code == 200
    refreshed = await client.post("/api/auth/refresh", headers=_refresh_cookie(old_refresh))
    assert refreshed.status_code == 200, refreshed.text
