"""Regression tests verifying SMTP delivery is offloaded to FastAPI BackgroundTasks.

Checks all four email-sending endpoints:
- POST /api/auth/admin/invitations
- POST /api/auth/forgot-password
- POST /api/auth/verify-email/send
- POST /api/auth/oauth/pending/email
"""
import asyncio
import logging
import threading
import time
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.main import app
from app.models.user import User
from app.services import onetime


class _SlowMockSMTP:
    """Fake smtplib.SMTP that records thread ID, start timestamp, and sleeps synchronously."""

    def __init__(self, delay: float, events: list[tuple[str, float, int]]):
        self.delay = delay
        self.events = events

    def __call__(self, host, port, *args, **kwargs):
        self.events.append(("smtp_start", time.perf_counter(), threading.get_ident()))
        time.sleep(self.delay)
        return self

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def ehlo(self):
        return (250, b"OK")

    def starttls(self, context=None):
        return (220, b"Ready")

    def login(self, user, password):
        return (235, b"OK")

    def sendmail(self, from_addr, to_addrs, msg):
        self.events.append(("smtp_sent", time.perf_counter(), threading.get_ident()))
        return {}


@pytest.fixture
def smtp_enabled(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_ENABLED", True)
    monkeypatch.setattr(settings, "SMTP_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_STARTTLS", False)
    monkeypatch.setattr(settings, "SMTP_USERNAME", "")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
    monkeypatch.setattr(settings, "SMTP_ALLOW_TO", "")


async def _run_with_tracking_db(db_session: AsyncSession, events: list[tuple[str, float, int]]):
    """Build an AsyncClient whose get_db override records when the DB dependency exits."""
    async def override_get_db():
        try:
            yield db_session
        finally:
            events.append(("db_closed", time.perf_counter(), threading.get_ident()))

    app.dependency_overrides[get_db] = override_get_db
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.asyncio
async def test_forgot_password_offloads_smtp_and_does_not_block_event_loop(
    db_session: AsyncSession,
    test_user: User,
    smtp_enabled,
):
    """Blocking smtplib.SMTP must run in a background worker thread after get_db closes,
    allowing concurrent event-loop ticks and concurrent requests to complete."""
    loop_thread_id = threading.get_ident()
    events: list[tuple[str, float, int]] = []
    smtp_delay = 0.25
    slow_smtp = _SlowMockSMTP(delay=smtp_delay, events=events)

    client = await _run_with_tracking_db(db_session, events)
    try:
        async with client:
            with patch("smtplib.SMTP", side_effect=slow_smtp):
                monitoring = True
                ticks = 0
                max_gap_ms = 0.0

                async def monitor():
                    nonlocal ticks, max_gap_ms
                    last = time.perf_counter()
                    while monitoring:
                        await asyncio.sleep(0.01)
                        now = time.perf_counter()
                        gap = (now - last) * 1000.0
                        if gap > max_gap_ms:
                            max_gap_ms = gap
                        ticks += 1
                        last = now

                monitor_task = asyncio.create_task(monitor())
                await asyncio.sleep(0.02)
                ticks = 0
                max_gap_ms = 0.0

                # Fire forgot-password alongside a concurrent /api/health request
                async def delayed_health():
                    await asyncio.sleep(0.05)
                    t0 = time.perf_counter()
                    r = await client.get("/api/health")
                    return r.status_code, (time.perf_counter() - t0) * 1000.0

                forgot_task = asyncio.create_task(
                    client.post("/api/auth/forgot-password", json={"email": test_user.email})
                )
                health_task = asyncio.create_task(delayed_health())

                resp, (health_status, health_ms) = await asyncio.gather(forgot_task, health_task)
                monitoring = False
                await monitor_task
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    assert health_status == 200
    # Concurrent health request must not be blocked by the 250ms SMTP sleep
    assert health_ms < 150.0, f"Concurrent /api/health was stalled ({health_ms:.1f}ms)"
    # Event loop monitor must keep ticking freely during the 250ms SMTP sleep
    assert ticks >= 10, f"Expected >=10 monitor ticks during 250ms SMTP sleep, got {ticks}"
    assert max_gap_ms < 150.0, f"Event loop stalled for {max_gap_ms:.1f}ms"

    names = [e[0] for e in events]
    assert "db_closed" in names
    assert "smtp_start" in names
    assert "smtp_sent" in names
    db_closed_ts = next(ts for name, ts, _ in events if name == "db_closed")
    smtp_start_ts, smtp_thread_id = next(
        (ts, tid) for name, ts, tid in events if name == "smtp_start"
    )
    assert smtp_thread_id != loop_thread_id, "smtplib.SMTP ran on the event-loop thread"
    assert db_closed_ts <= smtp_start_ts, "get_db session was still open when SMTP started"


@pytest.mark.asyncio
async def test_admin_invitation_offloads_smtp_after_db_close(
    db_session: AsyncSession,
    super_admin_token: str,
    smtp_enabled,
):
    """POST /api/auth/admin/invitations with invite_email runs SMTP in a worker thread after get_db closes."""
    loop_thread_id = threading.get_ident()
    events: list[tuple[str, float, int]] = []
    slow_smtp = _SlowMockSMTP(delay=0.1, events=events)

    client = await _run_with_tracking_db(db_session, events)
    try:
        async with client:
            with patch("smtplib.SMTP", side_effect=slow_smtp):
                resp = await client.post(
                    "/api/auth/admin/invitations",
                    json={"site_role": "normal", "invite_email": "invitee@example.com", "expires_in_days": 7},
                    cookies={"access_token": super_admin_token},
                )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 201
    db_closed_ts = next(ts for name, ts, _ in events if name == "db_closed")
    smtp_start_ts, smtp_thread_id = next(
        (ts, tid) for name, ts, tid in events if name == "smtp_start"
    )
    assert smtp_thread_id != loop_thread_id
    assert db_closed_ts <= smtp_start_ts


@pytest.mark.asyncio
async def test_verify_email_send_offloads_smtp_after_db_close(
    db_session: AsyncSession,
    test_user_token: str,
    monkeypatch,
    smtp_enabled,
):
    """POST /api/auth/verify-email/send runs SMTP in a worker thread after get_db closes."""
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)
    loop_thread_id = threading.get_ident()
    events: list[tuple[str, float, int]] = []
    slow_smtp = _SlowMockSMTP(delay=0.1, events=events)

    client = await _run_with_tracking_db(db_session, events)
    try:
        async with client:
            with patch("smtplib.SMTP", side_effect=slow_smtp):
                resp = await client.post(
                    "/api/auth/verify-email/send",
                    cookies={"access_token": test_user_token},
                )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    assert resp.json() == {"verified": False, "sent": True}
    db_closed_ts = next(ts for name, ts, _ in events if name == "db_closed")
    smtp_start_ts, smtp_thread_id = next(
        (ts, tid) for name, ts, tid in events if name == "smtp_start"
    )
    assert smtp_thread_id != loop_thread_id
    assert db_closed_ts <= smtp_start_ts


@pytest.mark.asyncio
async def test_oauth_pending_email_offloads_smtp_after_db_close(
    db_session: AsyncSession,
    smtp_enabled,
):
    """POST /api/auth/oauth/pending/email runs SMTP in a worker thread after get_db closes."""
    loop_thread_id = threading.get_ident()
    events: list[tuple[str, float, int]] = []
    slow_smtp = _SlowMockSMTP(delay=0.1, events=events)

    pend_key = await onetime.put(
        "oauth-pending",
        {"p": "x", "sub": "x-user-123", "name": "TestX", "n": "/p", "i": None, "a": True},
        ttl=1800,
    )

    client = await _run_with_tracking_db(db_session, events)
    try:
        async with client:
            with patch("smtplib.SMTP", side_effect=slow_smtp):
                resp = await client.post(
                    "/api/auth/oauth/pending/email",
                    json={"pending": pend_key, "email": "new-oauth@example.com"},
                )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    assert "pending" in resp.json()
    db_closed_ts = next(ts for name, ts, _ in events if name == "db_closed")
    smtp_start_ts, smtp_thread_id = next(
        (ts, tid) for name, ts, tid in events if name == "smtp_start"
    )
    assert smtp_thread_id != loop_thread_id
    assert db_closed_ts <= smtp_start_ts


@pytest.mark.asyncio
async def test_forgot_password_logs_error_when_send_returns_false(
    client: AsyncClient,
    test_user: User,
    caplog,
):
    """Failure logging in forgot_password is preserved when send_password_reset_email returns False."""
    with caplog.at_level(logging.ERROR, logger="app.routers.auth"):
        with patch("app.routers.auth.send_password_reset_email", return_value=False) as mocked:
            resp = await client.post("/api/auth/forgot-password", json={"email": test_user.email})

    assert resp.status_code == 200
    mocked.assert_called_once()
    assert any(
        f"Failed to send password reset email to {test_user.email}" in rec.message
        for rec in caplog.records
    )
