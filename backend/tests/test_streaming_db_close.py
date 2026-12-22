"""Regression and audit tests ensuring DB sessions close before streaming or file responses."""
import ast
import asyncio
import inspect
import io
import os
import shutil
import tempfile
import textwrap
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import pytest
from fastapi.routing import APIRoute
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.main import app
from app.models.billing import DesignImage, SharedCard
from app.models.file import File
from app.models.gacha import DrawMode, GachaSetStatus
from app.models.project import Project
from app.models.target import Target
from app.models.user import User
from app.services.gacha_engine import (
    add_gacha_prize,
    create_gacha_set,
    roll_gacha,
    update_gacha_set_status,
)


async def _call_asgi_and_trace_db_close(
    path: str,
    db_session: AsyncSession,
    headers: Optional[Dict[str, str]] = None,
) -> Tuple[int, Dict[str, str], bytes, List[str]]:
    """Invoke the FastAPI ASGI app and record ordering of db.close(), first body chunk, and get_db finally."""
    events: List[str] = []
    orig_close = db_session.close

    async def tracked_close():
        events.append("db_close")
        return await orig_close()

    async def override_get_db():
        db_session.close = tracked_close
        try:
            yield db_session
        finally:
            events.append("get_db_finally")
            db_session.close = orig_close

    saved_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db

    status_code = 0
    resp_headers: Dict[str, str] = {}
    body_chunks: List[bytes] = []
    first_chunk_seen = False

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()],
        "client": ("127.0.0.1", 12345),
        "server": ("test", 80),
    }

    received = False
    disconnect_event = asyncio.Event()

    async def receive():
        nonlocal received
        if not received:
            received = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await disconnect_event.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        nonlocal status_code, first_chunk_seen
        if message["type"] == "http.response.start":
            status_code = message["status"]
            resp_headers.update(
                {k.decode().lower(): v.decode() for k, v in message.get("headers", [])}
            )
        elif message["type"] == "http.response.body":
            chunk = message.get("body", b"")
            if chunk:
                if not first_chunk_seen:
                    first_chunk_seen = True
                    events.append("first_body_chunk")
                body_chunks.append(chunk)

    try:
        await app(scope, receive, send)
    finally:
        if saved_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = saved_override

    return status_code, resp_headers, b"".join(body_chunks), events


class TestStreamingDbCloseRuntime:
    """Verify db.close() is awaited before the first response body chunk is sent."""

    @pytest.mark.asyncio
    async def test_download_target_files_closes_db_before_streaming(
        self,
        db_session: AsyncSession,
        test_user: User,
        test_project: Project,
        test_target: Target,
    ):
        gacha_set = await create_gacha_set(
            db=db_session,
            project_id=test_project.id,
            name="Stream Close Gacha",
            draw_mode=DrawMode.REPEATABLE.value,
        )
        temp_dir = tempfile.mkdtemp()
        temp_file = os.path.join(temp_dir, "prize.txt")
        with open(temp_file, "wb") as f:
            f.write(b"prize payload bytes")

        try:
            file_rec = File(
                owner_id=test_user.id,
                project_id=test_project.id,
                filename="prize.txt",
                original_name="prize.txt",
                file_path=temp_file,
                file_size=19,
                uploaded_by=test_user.id,
            )
            db_session.add(file_rec)
            await db_session.flush()
            await add_gacha_prize(
                db=db_session,
                gacha_set_id=gacha_set.id,
                name="Prize",
                weight=100,
                file_id=file_rec.id,
                is_lose=False,
            )
            await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)
            await roll_gacha(db_session, gacha_set.id, test_target.id, 1)

            status_code, headers, body, events = await _call_asgi_and_trace_db_close(
                f"/api/download/{test_target.dl_token}",
                db_session,
            )

            assert status_code == 200
            assert headers["content-type"] == "application/zip"
            assert "attachment" in headers["content-disposition"]
            assert "db_close" in events
            assert "first_body_chunk" in events
            assert events.index("db_close") < events.index("first_body_chunk") < events.index("get_db_finally")

            with zipfile.ZipFile(io.BytesIO(body), "r") as zf:
                assert zf.read("prize.txt") == b"prize payload bytes"
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_download_member_prizes_closes_db_before_streaming(
        self,
        db_session: AsyncSession,
        test_user: User,
        test_user_token: str,
        test_project: Project,
        test_target: Target,
    ):
        gacha_set = await create_gacha_set(
            db=db_session,
            project_id=test_project.id,
            name="Member Zip Gacha",
            draw_mode=DrawMode.REPEATABLE.value,
        )
        temp_dir = tempfile.mkdtemp()
        temp_file = os.path.join(temp_dir, "member_prize.txt")
        with open(temp_file, "wb") as f:
            f.write(b"member zip payload")

        try:
            file_rec = File(
                owner_id=test_user.id,
                project_id=test_project.id,
                filename="member_prize.txt",
                original_name="member_prize.txt",
                file_path=temp_file,
                file_size=18,
                uploaded_by=test_user.id,
            )
            db_session.add(file_rec)
            await db_session.flush()
            await add_gacha_prize(
                db=db_session,
                gacha_set_id=gacha_set.id,
                name="Member Prize",
                weight=100,
                file_id=file_rec.id,
                is_lose=False,
            )
            await update_gacha_set_status(db_session, gacha_set.id, GachaSetStatus.ACTIVE.value)
            await roll_gacha(db_session, gacha_set.id, test_target.id, 1)

            status_code, headers, body, events = await _call_asgi_and_trace_db_close(
                f"/api/projects/{test_project.id}/targets/{test_target.id}/prizes.zip",
                db_session,
                headers={"Authorization": f"Bearer {test_user_token}"},
            )

            assert status_code == 200
            assert headers["content-type"] == "application/zip"
            assert "attachment" in headers["content-disposition"]
            assert "db_close" in events
            assert "first_body_chunk" in events
            assert events.index("db_close") < events.index("first_body_chunk") < events.index("get_db_finally")

            with zipfile.ZipFile(io.BytesIO(body), "r") as zf:
                assert zf.read("member_prize.txt") == b"member zip payload"
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_read_library_file_closes_db_before_streaming(
        self,
        db_session: AsyncSession,
        test_user: User,
        test_user_token: str,
    ):
        temp_dir = tempfile.mkdtemp()
        temp_file = os.path.join(temp_dir, "library.bin")
        payload = b"library-file-content-12345"
        with open(temp_file, "wb") as f:
            f.write(payload)

        try:
            file_rec = File(
                owner_id=test_user.id,
                project_id=None,
                filename="library.bin",
                original_name="library.bin",
                file_path=temp_file,
                file_size=len(payload),
                mime_type="application/octet-stream",
                file_type="file",
                uploaded_by=test_user.id,
            )
            db_session.add(file_rec)
            await db_session.commit()
            await db_session.refresh(file_rec)

            status_code, headers, body, events = await _call_asgi_and_trace_db_close(
                f"/api/files/{file_rec.id}/content",
                db_session,
                headers={"Authorization": f"Bearer {test_user_token}"},
            )

            assert status_code == 200
            assert headers["content-type"] == "application/octet-stream"
            assert body == payload
            assert "db_close" in events
            assert "first_body_chunk" in events
            assert events.index("db_close") < events.index("first_body_chunk") < events.index("get_db_finally")
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_shared_image_closes_db_before_streaming(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        temp_dir = tempfile.mkdtemp()
        temp_file = os.path.join(temp_dir, "card.png")
        payload = b"\x89PNG\r\n\x1a\nfake-png-bytes"
        with open(temp_file, "wb") as f:
            f.write(payload)

        try:
            now = datetime.now(timezone.utc)
            card = SharedCard(
                id="cardclose01",
                user_id=test_user.id,
                file_path=temp_file,
                title="Test Card",
                created_at=now,
                expires_at=now + timedelta(days=7),
            )
            db_session.add(card)
            await db_session.commit()

            status_code, headers, body, events = await _call_asgi_and_trace_db_close(
                f"/api/shared-cards/{card.id}/image",
                db_session,
            )

            assert status_code == 200
            assert headers["content-type"] == "image/png"
            assert headers["cache-control"] == "public, max-age=86400"
            assert body == payload
            assert "db_close" in events
            assert "first_body_chunk" in events
            assert events.index("db_close") < events.index("first_body_chunk") < events.index("get_db_finally")
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.mark.asyncio
    async def test_image_file_closes_db_before_streaming(
        self,
        db_session: AsyncSession,
        test_user: User,
    ):
        temp_dir = tempfile.mkdtemp()
        temp_file = os.path.join(temp_dir, "bg.webp")
        payload = b"RIFF\x00\x00\x00\x00WEBPfake"
        with open(temp_file, "wb") as f:
            f.write(payload)

        try:
            img = DesignImage(
                user_id=test_user.id,
                path=temp_file,
                bytes=len(payload),
                width=100,
                height=100,
            )
            db_session.add(img)
            await db_session.commit()
            await db_session.refresh(img)

            status_code, headers, body, events = await _call_asgi_and_trace_db_close(
                f"/api/design-images/{img.id}/file",
                db_session,
            )

            assert status_code == 200
            assert headers["content-type"] == "image/webp"
            assert headers["cache-control"] == "public, max-age=86400"
            assert body == payload
            assert "db_close" in events
            assert "first_body_chunk" in events
            assert events.index("db_close") < events.index("first_body_chunk") < events.index("get_db_finally")
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


def _response_aliases_in_module(module_tree: ast.AST, func_node: ast.AST) -> set:
    """Collect local/module names imported as fastapi.responses.StreamingResponse or FileResponse."""
    targets = {"StreamingResponse", "FileResponse"}
    aliases = set()
    for tree in (module_tree, func_node):
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module in (
                "fastapi.responses",
                "starlette.responses",
            ):
                for alias in node.names:
                    if alias.name in targets:
                        aliases.add(alias.asname or alias.name)
    return aliases


def _returns_streaming_or_file_response(func_node: ast.AsyncFunctionDef, aliases: set) -> List[int]:
    """Return line numbers of `return <StreamingResponse|FileResponse>(...)` statements."""
    lines = []
    for node in ast.walk(func_node):
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Call):
            fn = node.value.func
            name = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else None)
            if name in aliases:
                lines.append(node.lineno)
    return lines


def _db_close_lines(func_node: ast.AsyncFunctionDef, db_param: str) -> List[int]:
    """Return line numbers of `await <db_param>.close()` calls inside the endpoint."""
    lines = []
    for node in ast.walk(func_node):
        if (
            isinstance(node, ast.Await)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute)
            and node.value.func.attr == "close"
            and isinstance(node.value.func.value, ast.Name)
            and node.value.func.value.id == db_param
        ):
            lines.append(node.lineno)
    return lines


def _iter_api_routes(routes):
    """Yield all APIRoute instances, descending into FastAPI included routers."""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router") and hasattr(route.original_router, "routes"):
            yield from _iter_api_routes(route.original_router.routes)
        elif hasattr(route, "routes") and isinstance(route.routes, list):
            yield from _iter_api_routes(route.routes)


def test_all_streaming_and_file_routes_close_db_before_returning():
    """Audit every FastAPI route returning StreamingResponse or FileResponse with Depends(get_db)."""
    audited_endpoints = set()
    missing_close = []

    for route in _iter_api_routes(app.routes):
        db_param = None
        for dep in route.dependant.dependencies:
            if dep.call is get_db and dep.name:
                db_param = dep.name
                break
        if db_param is None:
            continue

        endpoint = route.endpoint
        mod = inspect.getmodule(endpoint)
        if mod is None:
            continue
        mod_tree = ast.parse(inspect.getsource(mod))
        fn_tree = ast.parse(textwrap.dedent(inspect.getsource(endpoint)))
        func_node = next(
            (n for n in fn_tree.body if isinstance(n, (ast.AsyncFunctionDef, ast.FunctionDef))),
            None,
        )
        if func_node is None:
            continue

        aliases = _response_aliases_in_module(mod_tree, func_node)
        return_lines = _returns_streaming_or_file_response(func_node, aliases)
        if not return_lines:
            continue

        audited_endpoints.add(endpoint.__name__)
        close_lines = _db_close_lines(func_node, db_param)
        if not close_lines or min(close_lines) >= min(return_lines):
            missing_close.append(f"{route.path} ({endpoint.__module__}.{endpoint.__name__})")

    expected_endpoints = {
        "download_target_files",
        "download_single_file",
        "download_member_prizes",
        "read_library_file",
        "shared_image",
        "image_file",
        "watch_events",
    }
    assert expected_endpoints.issubset(audited_endpoints), (
        f"Audit missed expected streaming/file endpoints: {expected_endpoints - audited_endpoints}"
    )
    assert not missing_close, (
        f"Streaming/FileResponse endpoints missing `await db.close()` before return: {missing_close}"
    )
