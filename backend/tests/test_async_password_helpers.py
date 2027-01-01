"""
Tests for async password helpers and event-loop non-blocking behavior.
"""
import ast
import asyncio
from pathlib import Path
import time

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.services.auth import authenticate_user, create_user
from app.utils import (
    hash_password as exported_hash_password,
    hash_password_async as exported_hash_password_async,
    verify_password as exported_verify_password,
    verify_password_async as exported_verify_password_async,
)
from app.utils.security import (
    hash_password,
    hash_password_async,
    verify_password,
    verify_password_async,
)


async def _measure_event_loop_lag(coro, interval_s: float = 0.01):
    """Run ``coro`` alongside a periodic timer and return (result, max_lag_ms, ticks)."""
    stop = asyncio.Event()
    lags_ms: list[float] = []

    async def monitor():
        loop = asyncio.get_running_loop()
        expected = loop.time() + interval_s
        while not stop.is_set():
            await asyncio.sleep(interval_s)
            now = loop.time()
            lags_ms.append(max(0.0, (now - expected) * 1000.0))
            expected = now + interval_s

    monitor_task = asyncio.create_task(monitor())
    try:
        # Let the monitor start ticking before running the workload
        await asyncio.sleep(interval_s)
        result = await coro
    finally:
        stop.set()
        await monitor_task

    return result, (max(lags_ms) if lags_ms else 0.0), len(lags_ms)


class TestAsyncPasswordHelpers:
    """Unit tests for hash_password_async and verify_password_async."""

    def test_sync_and_async_helpers_exported(self):
        """Both synchronous and async helpers remain exported from app.utils."""
        assert exported_hash_password is hash_password
        assert exported_verify_password is verify_password
        assert exported_hash_password_async is hash_password_async
        assert exported_verify_password_async is verify_password_async

    @pytest.mark.asyncio
    async def test_hash_and_verify_async_roundtrip(self):
        """Async helpers preserve bcrypt rounds=12 format and interoperate with sync helpers."""
        hashed = await hash_password_async("secure-pass-123")
        assert hashed.startswith("$2b$12$")
        assert verify_password("secure-pass-123", hashed) is True
        assert await verify_password_async("secure-pass-123", hashed) is True
        assert await verify_password_async("wrong-pass", hashed) is False

    @pytest.mark.asyncio
    async def test_async_helpers_preserve_64_char_truncation(self):
        """Async helpers apply the same 64-character truncation as sync helpers."""
        base = "あ" * 64
        extended = base + "追加文字"
        hashed = await hash_password_async(extended)
        assert await verify_password_async(base, hashed) is True
        assert await verify_password_async(extended, hashed) is True
        assert verify_password(base, hashed) is True


class TestEventLoopNonBlocking:
    """Regression tests confirming bcrypt work does not stall the event loop."""

    @pytest.mark.asyncio
    async def test_authenticate_user_does_not_block_event_loop(
        self, db_session: AsyncSession, test_user: User
    ):
        """authenticate_user offloads bcrypt so a 10ms timer keeps ticking without stalling."""
        user, max_lag_ms, ticks = await _measure_event_loop_lag(
            authenticate_user(db_session, test_user.email, "password123")
        )
        assert user is not None
        assert user.id == test_user.id
        assert ticks >= 5, f"Expected periodic timer to tick during bcrypt, got {ticks} ticks"
        assert max_lag_ms < 100.0, (
            f"Event loop stalled for {max_lag_ms:.1f}ms during authenticate_user "
            "(bcrypt may be running synchronously on the event loop)"
        )

    @pytest.mark.asyncio
    async def test_create_user_does_not_block_event_loop(self, db_session: AsyncSession):
        """create_user offloads bcrypt hashing so the event loop stays responsive."""
        user, max_lag_ms, ticks = await _measure_event_loop_lag(
            create_user(
                db=db_session,
                email="nonblocking-reg@example.com",
                password="password123",
                username="nonblocking",
            )
        )
        assert user.id is not None
        assert ticks >= 5, f"Expected periodic timer to tick during bcrypt, got {ticks} ticks"
        assert max_lag_ms < 100.0, (
            f"Event loop stalled for {max_lag_ms:.1f}ms during create_user "
            "(bcrypt may be running synchronously on the event loop)"
        )

    @pytest.mark.asyncio
    async def test_concurrent_verify_password_async_keeps_event_loop_responsive(self):
        """Four concurrent verify_password_async calls do not stall the event loop."""
        hashed = hash_password("concurrent-test-password")
        start = time.perf_counter()
        results, max_lag_ms, ticks = await _measure_event_loop_lag(
            asyncio.gather(
                *(verify_password_async("concurrent-test-password", hashed) for _ in range(4))
            )
        )
        wall_ms = (time.perf_counter() - start) * 1000.0
        assert results == [True, True, True, True]
        assert ticks >= 5
        assert max_lag_ms < 100.0, (
            f"Event loop stalled for {max_lag_ms:.1f}ms during 4x verify_password_async "
            f"(wall={wall_ms:.1f}ms)"
        )

    def test_no_async_def_calls_sync_password_helpers_directly(self):
        """No async def under backend/app/ may call synchronous hash_password or verify_password."""
        app_root = Path(__file__).resolve().parents[1] / "app"
        forbidden = {"hash_password", "verify_password"}
        violations: list[str] = []

        for py_file in sorted(app_root.rglob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if not isinstance(node, ast.AsyncFunctionDef):
                    continue
                for child in ast.walk(node):
                    if not isinstance(child, ast.Call):
                        continue
                    func = child.func
                    name = None
                    if isinstance(func, ast.Name):
                        name = func.id
                    elif isinstance(func, ast.Attribute):
                        name = func.attr
                    if name in forbidden:
                        rel = py_file.relative_to(app_root.parent)
                        violations.append(f"{rel}:{child.lineno} in async def {node.name} calls {name}()")

        assert violations == [], "Direct sync password calls in async functions:\n" + "\n".join(violations)
