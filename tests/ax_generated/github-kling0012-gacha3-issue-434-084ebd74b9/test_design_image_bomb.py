"""デザイン画像の展開爆弾（issue #434）: 小さな PNG で大きなメモリを使わせない。

受け入れの例:
- 12000x12000 の PNG は 413 か 422 で断られ、画像は保存されない。
- 普通の画像は今まで通り保存できる。
境界の例（してはいけないこと）:
- 画素数の上限を見る前に load() で展開しない。
- 展開の間もイベントループを止めない（ほかの要求が進める）。
"""
import asyncio
import io
import struct
import threading
import time
import zlib
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import pytest
from PIL import Image, ImageFile
from sqlalchemy import func, select

from app.config import settings
from app.models.billing import DesignImage, Entitlement
from app.services import design


def H(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


@lru_cache(maxsize=1)
def bomb_png() -> bytes:
    """12000x12000 の 1bit パレット PNG。実体は約 17KB だが、展開すると 144MP。"""
    width = height = 12000
    ihdr = struct.pack(">IIBBBBB", width, height, 1, 3, 0, 0, 0)
    palette = b"\x00\x00\x00\xff\xff\xff"
    row_bytes = (width + 7) // 8
    raw = b"".join(b"\x00" + b"\x00" * row_bytes for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"PLTE", palette)
        + _png_chunk(b"IDAT", zlib.compress(raw, 9))
        + _png_chunk(b"IEND", b"")
    )


def small_png(width: int = 1200, height: int = 900) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (200, 10, 10)).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def billing_on(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    return tmp_path


async def _grant_300(db, user) -> None:
    now = datetime.now(timezone.utc)
    db.add(Entitlement(user_id=user.id, tier=300, source="admin",
                       starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=1)))
    await db.commit()


async def test_design_upload_large_png_returns_413_or_422(
    client, test_user, test_user_token, db_session, billing_on
):
    """12000x12000 の PNG は 413 か 422 で断る。"""
    await _grant_300(db_session, test_user)
    r = await client.post(
        "/api/design-images",
        headers=H(test_user_token),
        files={"file": ("bomb.png", bomb_png(), "image/png")},
    )
    assert r.status_code in (413, 422), r.text


async def test_design_upload_large_png_is_not_saved(
    client, test_user, test_user_token, db_session, billing_on
):
    """12000x12000 の PNG を断った後、行もファイルも残さない。"""
    await _grant_300(db_session, test_user)
    await client.post(
        "/api/design-images",
        headers=H(test_user_token),
        files={"file": ("bomb.png", bomb_png(), "image/png")},
    )
    assert await db_session.scalar(select(func.count(DesignImage.id))) == 0
    design_dir = billing_on / "design"
    saved = list(design_dir.rglob("*")) if design_dir.exists() else []
    assert saved == []


async def test_design_upload_normal_png_is_still_saved(
    client, test_user, test_user_token, db_session, billing_on
):
    """普通の大きさの PNG は今まで通り 201 で保存できる。"""
    await _grant_300(db_session, test_user)
    r = await client.post(
        "/api/design-images",
        headers=H(test_user_token),
        files={"file": ("ok.png", small_png(), "image/png")},
    )
    assert r.status_code == 201, r.text
    row = await db_session.scalar(select(DesignImage))
    assert row is not None and row.width == 1200 and row.height == 900


def _encoded(fmt: str) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (320, 240), (10, 120, 200)).save(buf, fmt)
    return buf.getvalue()


async def test_design_upload_allowed_formats_are_still_saved(
    client, test_user, test_user_token, db_session, billing_on
):
    """PNG・JPEG・WebP・GIF は形式を絞りすぎず、今まで通り保存できる。"""
    await _grant_300(db_session, test_user)
    for fmt, mime in (("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp"), ("GIF", "image/gif")):
        r = await client.post(
            "/api/design-images",
            headers=H(test_user_token),
            files={"file": (f"ok.{fmt.lower()}", _encoded(fmt), mime)},
        )
        assert r.status_code == 201, f"{fmt}: {r.text}"


async def test_design_upload_large_png_rejected_before_decode(
    db_session, test_user, billing_on, monkeypatch
):
    """画素数の上限を超える画像は、load() で展開する前に断る。"""
    await _grant_300(db_session, test_user)
    real_load = ImageFile.ImageFile.load
    called = {"value": False}

    def track_load(self):
        called["value"] = True
        return real_load(self)

    monkeypatch.setattr(ImageFile.ImageFile, "load", track_load)
    error = None
    try:
        await design.save_image(db_session, test_user, bomb_png(), "bomb.png")
    except Exception as e:  # 断り方が 413/422 の HTTPException であること
        error = e
    assert error is not None, "大きすぎる画像を断らなかった"
    assert not called["value"], "画素数の上限を見る前に load() で展開した"
    assert getattr(error, "status_code", None) in (413, 422), repr(error)


async def test_design_upload_decode_does_not_block_event_loop(
    db_session, test_user, billing_on, monkeypatch
):
    """展開の間もイベントループが進み、ほかの処理が待たされない。"""
    await _grant_300(db_session, test_user)
    real_load = ImageFile.ImageFile.load
    started = threading.Event()

    def slow_load(self):
        started.set()
        time.sleep(0.5)
        return real_load(self)

    monkeypatch.setattr(ImageFile.ImageFile, "load", slow_load)

    async def tick():
        began = time.monotonic()
        await asyncio.to_thread(started.wait, 2.0)
        await asyncio.sleep(0.02)
        return time.monotonic() - began

    ticker = asyncio.create_task(tick())
    await design.save_image(db_session, test_user, small_png(), "ok.png")
    elapsed = await ticker
    assert elapsed < 0.25, f"展開中にイベントループが {elapsed:.2f} 秒止まった"
