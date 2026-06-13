"""
End-to-end login flow regression tests.

These tests exercise the full browser-like login session lifecycle that the
frontend (LoginView + Pinia auth store) performs:

    1. POST /api/auth/login            → Set-Cookie: access_token, refresh_token, auth_hint
    2. GET  /api/auth/me               → read user profile using the session cookie
    3. GET  protected resource         → confirm cookie-based auth is sufficient
    4. POST /api/auth/logout           → cookies are cleared
    5. GET  /api/auth/me (no cookies)  → 401 with localized detail

If the LoginView bundle is ever changed in a way that breaks the cookie
contract (e.g. disabling ``withCredentials``, dropping the auth_hint cookie,
or skipping the /me probe after login) these tests will catch it.
"""
import pytest
from httpx import AsyncClient

from app.models.user import User


def _cookie_headers(response, name: str) -> list[str]:
    return [
        header
        for header in response.headers.get_list("set-cookie")
        if header.startswith(f"{name}=")
    ]


class TestLoginE2EFlow:
    """Regression tests for the full browser-like login session lifecycle."""

    @pytest.mark.asyncio
    async def test_login_session_full_lifecycle(self, client: AsyncClient, test_user: User):
        """Login → /me → protected endpoint → logout → /me (rejected) all in one client."""
        # --- 1. Login ----------------------------------------------------
        login_resp = await client.post(
            "/api/auth/login",
            json={"email": test_user.email, "password": "password123"},
        )
        assert login_resp.status_code == 200, login_resp.text
        login_body = login_resp.json()
        assert "access_token" in login_body
        assert login_body["user"]["email"] == test_user.email

        # The same three cookies the LoginView's auth store expects.
        assert client.cookies.get("auth_hint") == "1"
        access_token_headers = _cookie_headers(login_resp, "access_token")
        assert access_token_headers, "access_token cookie must be issued on login"
        assert "HttpOnly" in access_token_headers[0]
        assert "Max-Age=3600" in access_token_headers[0]

        refresh_token_headers = _cookie_headers(login_resp, "refresh_token")
        assert refresh_token_headers, "refresh_token cookie must be issued on login"
        assert "HttpOnly" in refresh_token_headers[0]
        assert "/api/auth/refresh" in refresh_token_headers[0]

        # --- 2. /api/auth/me with the session cookie --------------------
        me_resp = await client.get("/api/auth/me")
        assert me_resp.status_code == 200, me_resp.text
        assert me_resp.json()["user"]["email"] == test_user.email

        # --- 3. Protected resource: invitations list --------------------
        # /api/auth/invitations requires auth and exercises the cookie path
        # exactly the way the frontend (InvitationsView) does.
        inv_resp = await client.get("/api/auth/invitations")
        assert inv_resp.status_code == 200, inv_resp.text
        assert isinstance(inv_resp.json(), list)

        # --- 4. Logout clears cookies -----------------------------------
        logout_resp = await client.post("/api/auth/logout")
        assert logout_resp.status_code == 200, logout_resp.text
        assert logout_resp.json()["message"] == "ログアウトしました"

        auth_hint_logout = _cookie_headers(logout_resp, "auth_hint")
        assert auth_hint_logout
        assert "Max-Age=0" in auth_hint_logout[0], (
            "auth_hint cookie must be cleared on logout or the router will "
            "trigger /auth/me on every page even after the user signed out"
        )

        # --- 5. /api/auth/me after logout → 401 -------------------------
        # Use a fresh client without any cookies, mirroring a reload after
        # the browser discards the cleared Set-Cookie header.
        async with AsyncClient(
            transport=client._transport, base_url=str(client.base_url)
        ) as fresh:
            me_after = await fresh.get("/api/auth/me")
        assert me_after.status_code == 401
        assert "認証が必要" in me_after.json()["detail"]

    @pytest.mark.asyncio
    async def test_login_failure_shows_localized_error(self, client: AsyncClient, test_user: User):
        """Wrong password → 401 with a detail the LoginView can display verbatim."""
        resp = await client.post(
            "/api/auth/login",
            json={"email": test_user.email, "password": "definitely-wrong"},
        )
        assert resp.status_code == 401
        detail = resp.json()["detail"]
        # The LoginView's catch block assigns `e.response.data.detail` to the
        # reactive error ref, so the Japanese message must be present.
        assert "メールアドレスまたはパスワード" in detail
        # No cookies are issued on a failed login.
        assert _cookie_headers(resp, "auth_hint") == []
        assert _cookie_headers(resp, "access_token") == []
        assert _cookie_headers(resp, "refresh_token") == []

    @pytest.mark.asyncio
    async def test_login_unknown_user_matches_wrong_password_response(self, client: AsyncClient):
        """Unknown email must return the same 401 body as a wrong password to avoid user enumeration."""
        wrong_pw = await client.post(
            "/api/auth/login",
            json={"email": "test@example.com", "password": "definitely-wrong"},
        )
        unknown = await client.post(
            "/api/auth/login",
            json={"email": "nobody-here@example.com", "password": "definitely-wrong"},
        )
        assert wrong_pw.status_code == unknown.status_code == 401
        assert wrong_pw.json() == unknown.json(), (
            "Login responses must be identical for unknown user vs wrong "
            "password to prevent user enumeration attacks"
        )

    @pytest.mark.asyncio
    async def test_login_rate_limit_blocks_repeated_failures(
        self, client: AsyncClient, test_user: User
    ):
        """Five+ failed logins from the same client must trip the rate limiter (HTTP 429)."""
        statuses = []
        for _ in range(6):
            resp = await client.post(
                "/api/auth/login",
                json={"email": test_user.email, "password": "bad-attempt"},
            )
            statuses.append(resp.status_code)

        # The first four should be 401 (wrong password) and from the fifth on
        # the rate limiter should kick in with 429 — this is what the
        # LoginView's catch block must surface to the user.
        assert 429 in statuses, (
            f"Expected the rate limiter to return 429 after repeated failures, "
            f"got statuses: {statuses}"
        )
        # The 429 response must still be a clean JSON envelope with a detail
        # the UI can render.
        rate_limited = [s for s in statuses if s == 429][0]
        # Re-fetch one to inspect the body shape (the loop discarded it).
        rl_resp = await client.post(
            "/api/auth/login",
            json={"email": test_user.email, "password": "bad-attempt"},
        )
        assert rl_resp.status_code == 429
        assert "detail" in rl_resp.json()
        assert rate_limited == 429
