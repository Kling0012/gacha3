"""遅い SMTP が非同期の要求を止めないこと（issue #427）。

`/api/auth/forgot-password` は SMTP の送信を待たずに応答を始め、送信中でも同じ worker の
`/api/health` が止まらないことを確かめる。SMTP は monkeypatch で遅くし、外部には触れない。
"""
import asyncio
import json
import threading
import time
from types import SimpleNamespace

import pytest

from app.database import get_db
from app.main import app as asgi_app
from app.middleware import rate_limit
from app.services import email as email_module


FORGOT_PATH = "/api/auth/forgot-password"
HEALTH_PATH = "/api/health"
SMTP_DELAY_SECONDS = 1.0
RESPONSE_DEADLINE_SECONDS = 0.5


def _smtp_settings() -> SimpleNamespace:
    return SimpleNamespace(
        SMTP_ENABLED=True,
        SMTP_HOST="example-smtp.invalid",
        SMTP_PORT=587,
        SMTP_USERNAME="",
        SMTP_PASSWORD="",
        SMTP_FROM="noreply@example.com",
        SMTP_STARTTLS=False,
        SMTP_SKIP_SSL_VERIFY=False,
        SMTP_ALLOW_TO="",
        SMTP_FALLBACK_HOST="",
        SMTP_FALLBACK_PORT=1025,
    )


class _SlowSmtp:
    """sendmail の間だけ待つ SMTP。送信の開始・終了時刻を記録する。"""

    def __init__(self, entered: threading.Event, finished: threading.Event, sent_to: list[str], timestamps: dict):
        self.entered = entered
        self.finished = finished
        self.sent_to = sent_to
        self.timestamps = timestamps

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def ehlo(self):
        pass

    def starttls(self, context=None):
        pass

    def login(self, username, password):
        pass

    def sendmail(self, from_addr, to_addr, message):
        self.sent_to.append(to_addr)
        self.timestamps["entered_at"] = time.perf_counter()
        self.entered.set()
        time.sleep(SMTP_DELAY_SECONDS)
        self.timestamps["finished_at"] = time.perf_counter()
        self.finished.set()


def _install_slow_smtp(monkeypatch: pytest.MonkeyPatch):
    entered = threading.Event()
    finished = threading.Event()
    sent_to: list[str] = []
    timestamps: dict[str, float] = {}

    def make_smtp(*args, **kwargs):
        return _SlowSmtp(entered, finished, sent_to, timestamps)

    monkeypatch.setattr(email_module.smtplib, "SMTP", make_smtp)
    monkeypatch.setattr(email_module, "settings", _smtp_settings())
    return entered, finished, sent_to, timestamps


@pytest.fixture(autouse=True)
def _isolate_rate_limit(monkeypatch: pytest.MonkeyPatch):
    """Redis には触れず、前の試験の回数を引き継がない。"""

    async def no_redis():
        return None

    rate_limit._fallback_store.clear()
    monkeypatch.setattr(rate_limit, "_get_redis", no_redis)


@pytest.fixture
async def app_with_test_db(db_session):
    async def override_get_db():
        yield db_session

    asgi_app_previous = asgi_app.dependency_overrides.get(get_db)
    asgi_app.dependency_overrides[get_db] = override_get_db
    try:
        yield
    finally:
        if asgi_app_previous is None:
            asgi_app.dependency_overrides.pop(get_db, None)
        else:
            asgi_app.dependency_overrides[get_db] = asgi_app_previous


class _HealthWaitingSession:
    """health の SELECT 1 だけを待たせ、ほかの問い合わせは本物の session に渡す。"""

    def __init__(self, real, waiting: asyncio.Event, gate: asyncio.Event):
        self._real = real
        self._waiting = waiting
        self._gate = gate

    def __getattr__(self, name):
        return getattr(self._real, name)

    async def execute(self, statement, *args, **kwargs):
        if str(statement).strip().upper() == "SELECT 1":
            self._waiting.set()
            await self._gate.wait()
            return None
        return await self._real.execute(statement, *args, **kwargs)


async def test_forgot_password_does_not_block_concurrent_health_when_smtp_is_slow(
    client, db_session, test_user, monkeypatch: pytest.MonkeyPatch
):
    entered, _finished, _sent_to, _timestamps = _install_slow_smtp(monkeypatch)

    health_waiting = asyncio.Event()
    health_gate = asyncio.Event()
    waiting_session = _HealthWaitingSession(db_session, health_waiting, health_gate)

    async def override_get_db():
        yield waiting_session

    asgi_app_previous = asgi_app.dependency_overrides.get(get_db)
    asgi_app.dependency_overrides[get_db] = override_get_db
    try:
        health_task = asyncio.create_task(client.get(HEALTH_PATH))
        await asyncio.wait_for(health_waiting.wait(), timeout=1)

        loop = asyncio.get_running_loop()

        def release_health_when_smtp_starts():
            entered.wait(2)
            loop.call_soon_threadsafe(health_gate.set)

        releaser = threading.Thread(target=release_health_when_smtp_starts, daemon=True)
        releaser.start()

        started = time.perf_counter()
        forgot_task = asyncio.create_task(
            client.post(FORGOT_PATH, json={"email": test_user.email})
        )
        health_response = await asyncio.wait_for(health_task, timeout=2)
        health_elapsed = time.perf_counter() - started

        forgot_response = await asyncio.wait_for(forgot_task, timeout=2)
        releaser.join(timeout=1)
    finally:
        if asgi_app_previous is None:
            asgi_app.dependency_overrides.pop(get_db, None)
        else:
            asgi_app.dependency_overrides[get_db] = asgi_app_previous

    assert entered.is_set()
    assert forgot_response.status_code == 200
    assert health_response.status_code == 200
    assert health_elapsed < RESPONSE_DEADLINE_SECONDS


def _forgot_scope(email: str) -> tuple[dict, bytes]:
    body = json.dumps({"email": email}).encode()
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": FORGOT_PATH,
        "raw_path": FORGOT_PATH.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
        ],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
        "state": {},
    }
    return scope, body


async def _call_forgot(email: str) -> tuple[float, float, int]:
    """応答開始の絶対時刻と経過秒、状態コードを返す。"""
    scope, body = _forgot_scope(email)
    request_sent = False
    response_started_at = None
    response_status = None

    async def receive():
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        nonlocal response_started_at, response_status
        if message["type"] == "http.response.start" and response_started_at is None:
            response_started_at = time.perf_counter()
            response_status = message["status"]

    started = time.perf_counter()
    await asyncio.wait_for(asgi_app(scope, receive, send), timeout=3)

    assert response_started_at is not None
    return response_started_at, response_started_at - started, response_status


async def test_forgot_password_response_starts_before_slow_smtp_finishes_for_existing_and_missing(
    app_with_test_db, test_user, monkeypatch: pytest.MonkeyPatch
):
    entered, finished, sent_to, timestamps = _install_slow_smtp(monkeypatch)

    existing_started_at, existing_elapsed, existing_status = await _call_forgot(test_user.email)
    await asyncio.wait_for(asyncio.to_thread(finished.wait, 2), timeout=2)
    missing_started_at, missing_elapsed, missing_status = await _call_forgot("missing@example.com")

    assert existing_status == 200
    assert missing_status == 200
    assert sent_to == [test_user.email]
    assert entered.is_set()
    assert finished.is_set()
    assert existing_started_at < timestamps["finished_at"]
    assert existing_elapsed < RESPONSE_DEADLINE_SECONDS
    assert missing_elapsed < RESPONSE_DEADLINE_SECONDS
    assert abs(existing_elapsed - missing_elapsed) < RESPONSE_DEADLINE_SECONDS
