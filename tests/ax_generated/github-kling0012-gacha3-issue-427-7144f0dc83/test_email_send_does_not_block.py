"""メール送信を SMTP に待たせない（issue #427）。

外の SMTP・Redis には触らない。smtplib.SMTP を遅い偽物に差し替え、
レスポンス本体を送った瞬間と SMTP 送信の開始・終了を比べる。
ASGITransport は background task が終わるまで戻らないため、
client.post が戻った時刻ではなくレスポンスを送った瞬間を使う。
"""
from __future__ import annotations

import asyncio
import smtplib
import threading
import time

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.database import get_db
from app.main import app
from app.middleware import rate_limit
from app.services import onetime


SMTP_DELAY = 1.0
RESPONSE_WAIT_LIMIT = 0.5  # SMTP の偽物は 1 秒待つので、待っていたら越える


class ResponseTimings:
    """パスごとに、レスポンス本体を送った瞬間を記録する。"""

    def __init__(self) -> None:
        self.events: list[tuple[str, float]] = []

    def last_for(self, path: str) -> float:
        stamps = [stamp for recorded_path, stamp in self.events if recorded_path == path]
        assert stamps, f"no response recorded for {path}"
        return stamps[-1]


class TimingMiddleware:
    """ASGI の send を包み、最後のレスポンス本体を送った時刻を記録する。"""

    def __init__(self, app, timings: ResponseTimings) -> None:
        self.app = app
        self.timings = timings

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_wrapper(message):
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                self.timings.events.append((scope["path"], time.monotonic()))
            await send(message)

        await self.app(scope, receive, send_wrapper)


class SlowSmtp:
    """smtplib.SMTP の偽物。sendmail で指定秒だけ止まる。"""

    def __init__(self, recorder: "SlowSmtpRecorder") -> None:
        self.recorder = recorder

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def ehlo(self):
        pass

    def starttls(self, context=None):
        pass

    def login(self, user, password):
        pass

    def sendmail(self, from_addr, to_addr, msg):
        self.recorder.started_at = time.monotonic()
        self.recorder.entered.set()
        time.sleep(self.recorder.delay)
        self.recorder.recipients.append(to_addr)
        self.recorder.finished_at = time.monotonic()


class SlowSmtpRecorder:
    def __init__(self, delay: float = SMTP_DELAY) -> None:
        self.delay = delay
        self.entered = threading.Event()
        self.started_at: float | None = None
        self.finished_at: float | None = None
        self.recipients: list[str] = []

    def smtp_factory(self, *args, **kwargs):
        return SlowSmtp(self)


@pytest.fixture(autouse=True)
def no_external_services(monkeypatch: pytest.MonkeyPatch):
    """Redis には触らず、回数制限と一時値は試験ごとに空にする。"""
    async def no_redis():
        return None

    monkeypatch.setattr(rate_limit, "_get_redis", no_redis)
    rate_limit._fallback_store.clear()
    onetime._mem.clear()
    yield
    rate_limit._fallback_store.clear()
    onetime._mem.clear()


@pytest.fixture
def slow_smtp(monkeypatch: pytest.MonkeyPatch) -> SlowSmtpRecorder:
    recorder = SlowSmtpRecorder()
    monkeypatch.setattr(settings, "SMTP_ENABLED", True)
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_STARTTLS", True)
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_ALLOW_TO", "")
    monkeypatch.setattr(smtplib, "SMTP", recorder.smtp_factory)
    monkeypatch.setattr(smtplib, "SMTP_SSL", recorder.smtp_factory)
    return recorder


@pytest.fixture
async def timing_client(db_session):
    """レスポンスを返した瞬間を記録する client。get_db は試験用 DB に向ける。"""

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    timings = ResponseTimings()
    transport = ASGITransport(app=TimingMiddleware(app, timings))
    async with AsyncClient(transport=transport, base_url="http://test") as async_client:
        yield async_client, timings

    app.dependency_overrides.clear()


async def wait_for_send(recorder: SlowSmtpRecorder, timeout: float = 3.0) -> None:
    deadline = time.monotonic() + timeout
    while recorder.finished_at is None and time.monotonic() < deadline:
        await asyncio.sleep(0.01)
    assert recorder.finished_at is not None, "SMTP 送信が終わらなかった"


async def test_forgot_password_slow_smtp_does_not_block_health(
    timing_client, test_user, slow_smtp
):
    """SMTP が遅くても、同時の /api/health がすぐ返る。"""
    client, timings = timing_client
    loop = asyncio.get_running_loop()
    health_future = None

    def schedule_health():
        nonlocal health_future
        health_future = asyncio.run_coroutine_threadsafe(client.get("/api/health"), loop)

    waiter = threading.Thread(
        target=lambda: slow_smtp.entered.wait(3.0) and schedule_health(),
        daemon=True,
    )
    waiter.start()

    post_response = await client.post(
        "/api/auth/forgot-password", json={"email": test_user.email}
    )
    deadline = time.monotonic() + 3.0
    while health_future is None and time.monotonic() < deadline:
        await asyncio.sleep(0.01)
    assert health_future is not None, "SMTP 送信が始まらなかった"
    health_response = await asyncio.wrap_future(health_future)

    assert post_response.status_code == 200
    assert health_response.status_code == 200
    assert slow_smtp.started_at is not None
    health_at = timings.last_for("/api/health")
    assert health_at - slow_smtp.started_at < RESPONSE_WAIT_LIMIT
    await wait_for_send(slow_smtp)
    assert slow_smtp.recipients == [test_user.email]


async def test_forgot_password_existing_and_unknown_email_respond_without_waiting_for_smtp(
    timing_client, test_user, slow_smtp
):
    """アカウントが有る場合も無い場合も、応答は SMTP を待たない。"""
    client, timings = timing_client

    started = time.monotonic()
    existing = await client.post(
        "/api/auth/forgot-password", json={"email": test_user.email}
    )
    existing_at = timings.last_for("/api/auth/forgot-password")
    assert existing.status_code == 200
    assert existing_at - started < RESPONSE_WAIT_LIMIT

    await wait_for_send(slow_smtp)
    assert slow_smtp.recipients == [test_user.email]

    started = time.monotonic()
    unknown = await client.post(
        "/api/auth/forgot-password", json={"email": "unknown@example.com"}
    )
    unknown_at = timings.last_for("/api/auth/forgot-password")
    assert unknown.status_code == 200
    assert unknown_at - started < RESPONSE_WAIT_LIMIT
    assert slow_smtp.recipients == [test_user.email]


async def test_admin_invitation_slow_smtp_responds_without_waiting(
    timing_client, super_admin_token, slow_smtp
):
    """招待作成の応答は SMTP を待たない。"""
    client, timings = timing_client
    started = time.monotonic()
    response = await client.post(
        "/api/auth/admin/invitations",
        headers={"Authorization": f"Bearer {super_admin_token}"},
        json={
            "invite_email": "invitee@example.com",
            "site_role": "normal",
            "expires_in_days": 7,
        },
    )
    responded_at = timings.last_for("/api/auth/admin/invitations")
    assert response.status_code == 201
    assert responded_at - started < RESPONSE_WAIT_LIMIT
    await wait_for_send(slow_smtp)
    assert slow_smtp.recipients == ["invitee@example.com"]


async def test_oauth_pending_email_slow_smtp_responds_without_waiting(
    timing_client, slow_smtp
):
    """OAuth のメール確認送信の応答は SMTP を待たない。"""
    client, timings = timing_client
    pending = await onetime.put("oauth-pending", {"p": "x", "s": "X-1"})
    started = time.monotonic()
    response = await client.post(
        "/api/auth/oauth/pending/email",
        json={"pending": pending, "email": "oauth-new@example.com"},
    )
    responded_at = timings.last_for("/api/auth/oauth/pending/email")
    assert response.status_code == 200
    assert responded_at - started < RESPONSE_WAIT_LIMIT
    await wait_for_send(slow_smtp)
    assert slow_smtp.recipients == ["oauth-new@example.com"]


async def test_verify_email_send_slow_smtp_responds_without_waiting(
    timing_client, test_user, test_user_token, slow_smtp, monkeypatch
):
    """メールアドレス確認送信の応答は SMTP を待たない。"""
    client, timings = timing_client
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)
    started = time.monotonic()
    response = await client.post(
        "/api/auth/verify-email/send",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    responded_at = timings.last_for("/api/auth/verify-email/send")
    assert response.status_code == 200
    assert responded_at - started < RESPONSE_WAIT_LIMIT
    await wait_for_send(slow_smtp)
    assert slow_smtp.recipients == [test_user.email]
