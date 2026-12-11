"""デザイン（2026-11-24 設計案 v13、段 8・9）: 画像のアップロードと受け取りページのデザインの値。

画像: Pillow で開けた物だけ（SVG 不可）、メタデータを落として WebP に。容量に数えず DESIGN_IMAGES_MAX（20）枚まで。
デザインの値（tokens）は決まった鍵だけ。色は #rrggbb、フォントと用意した背景は一覧の中から。
"""
import asyncio
import io
import os
import re
import uuid
from threading import Lock
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.billing import DesignImage, Theme
from app.models.project import Project
from app.models.user import User

MAX_INPUT = 10 * 1024 * 1024
MAX_SIDE = 2400
MAX_PIXELS = 40_000_000  # 展開でメモリを使い切らない上限
FORMATS = ("PNG", "JPEG", "WEBP", "GIF")
COLOR_KEYS = ("accent", "background", "card", "text")
FONTS = ("system", "rounded", "serif", "mincho")
PRESETS = ("none", "dots", "stripe", "gradient")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_decoding = Lock()  # 展開は 1 枚で数百 MB になり得るので 1 本ずつ


def clean_tokens(raw: Optional[dict]) -> Optional[dict]:
    """決まった鍵だけを通す。形の違う値は 422。"""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="デザインの値が正しくありません")
    out: dict = {}
    for k, v in raw.items():
        if k in COLOR_KEYS:
            if not isinstance(v, str) or not HEX.match(v):
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{k} の色は #rrggbb で指定してください")
            out[k] = v.lower()
        elif k == "font":
            if v not in FONTS:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="フォントが正しくありません")
            out[k] = v
        elif k == "preset":
            if v not in PRESETS:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="背景が正しくありません")
            out[k] = v
        elif k == "bg_image_id":
            if v is not None and not isinstance(v, int):
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="背景の画像が正しくありません")
            out[k] = v
        else:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{k} は設定できません")
    return out


def image_dir(user_id: int) -> str:
    d = os.path.join(settings.UPLOAD_DIR, "design", str(user_id))
    os.makedirs(d, exist_ok=True)
    return d


async def count_images(db: AsyncSession, user_id: int) -> int:
    return int(await db.scalar(select(func.count(DesignImage.id)).where(DesignImage.user_id == user_id)) or 0)


async def save_image(db: AsyncSession, user: User, data: bytes, filename: str = "") -> DesignImage:
    if len(data) > MAX_INPUT:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="画像は 10MB までです")
    if filename.lower().endswith(".svg") or data.lstrip()[:5].lower() in (b"<svg ", b"<?xml"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="SVG は使用できません")
    if await count_images(db, user.id) >= settings.DESIGN_IMAGES_MAX:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"画像は {settings.DESIGN_IMAGES_MAX} 枚までです。不要な画像を削除してください")
    content, width, height = await asyncio.to_thread(_to_webp, data)
    path = os.path.join(image_dir(user.id), f"{uuid.uuid4().hex}.webp")
    with open(path, "wb") as f:
        f.write(content)
    row = DesignImage(user_id=user.id, path=path, bytes=len(content), width=width, height=height)
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


def _to_webp(data: bytes) -> tuple[bytes, int, int]:
    """画素数を確かめてから展開し、メタデータを落とした WebP にする（イベントループを止めないようスレッドから呼ぶ）。"""
    from PIL import Image, UnidentifiedImageError
    with _decoding:
        try:
            with Image.open(io.BytesIO(data), formats=FORMATS) as src:
                if src.width * src.height > MAX_PIXELS:
                    raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="画像の縦横が大きすぎます")
                im = src.convert("RGBA") if src.mode in ("RGBA", "LA", "P") else src.convert("RGB")
            im.thumbnail((MAX_SIDE, MAX_SIDE))
            clean = Image.new(im.mode, im.size)  # メタデータ（EXIF など）を持たない新しい画像に写す
            clean.paste(im)
            buf = io.BytesIO()
            clean.save(buf, "WEBP", quality=86)
            return buf.getvalue(), clean.width, clean.height
        except HTTPException:
            raise
        except Image.DecompressionBombError:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="画像の縦横が大きすぎます")
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="画像を読み込めませんでした")


def image_url(image_id: Optional[int]) -> Optional[str]:
    return f"/api/design-images/{image_id}/file" if image_id else None


async def theme_for(db: AsyncSession, owner: User, project: Optional[Project]) -> Optional[dict]:
    """受け取りページに出すデザイン。イベントの個別 → 配信者の既定。プランが 300 未満なら None（データは消さない）。"""
    from app.services.entitlements import can_theme, tier_of
    if owner is None or not can_theme(await tier_of(db, owner)):
        return None
    th = None
    if project is not None and project.theme_id:
        th = await db.get(Theme, project.theme_id)
        if th is not None and th.user_id != owner.id:
            th = None
    if th is None:
        th = (await db.execute(select(Theme).where(Theme.user_id == owner.id, Theme.is_default == True))).scalars().first()  # noqa: E712
    if th is None or not th.tokens:
        return None
    t = dict(th.tokens)
    return {"tokens": {k: v for k, v in t.items() if k != "bg_image_id"}, "bg_url": image_url(t.get("bg_image_id"))}
