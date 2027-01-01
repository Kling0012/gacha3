"""デザインの口（2026-11-24 段 8・9）。BILLING_ENABLED が false なら 404。

GET/POST /api/design-images・DELETE /api/design-images/{id}・GET /api/design-images/{id}/file（公開、受け取りページの背景）
GET /api/theme・PUT /api/theme {tokens, project_id?}（300 から）
GET/PUT /api/me/index-design（/me の索引をどの受け取りページのデザインに合わせるか）
"""
import os
from typing import Optional

from fastapi import APIRouter, Depends, File as Upload, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.models.billing import DesignImage, Theme
from app.models.project import Project
from app.models.user import User
from app.routers.auth import get_current_user
from app.services import design
from app.services.entitlements import billing_enabled, can_theme, tier_of

router = APIRouter()


def _need() -> None:
    if not billing_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


async def _need_theme(db, user) -> int:
    tier = await tier_of(db, user)
    if not can_theme(tier):
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="デザインの設定は 300 円プランから利用できます")
    return tier


def _img(r: DesignImage) -> dict:
    return {"id": r.id, "url": design.image_url(r.id), "width": r.width, "height": r.height}


@router.get("/design-images")
async def list_images(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    rows = (await db.execute(select(DesignImage).where(DesignImage.user_id == user.id).order_by(DesignImage.id))).scalars().all()
    return {"items": [_img(r) for r in rows], "max": settings.DESIGN_IMAGES_MAX}


@router.post("/design-images", status_code=status.HTTP_201_CREATED)
async def upload_image(file: UploadFile = Upload(...), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    await _need_theme(db, user)
    data = await file.read(design.MAX_INPUT + 1)
    return _img(await design.save_image(db, user, data, file.filename or ""))


@router.delete("/design-images/{image_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_image(image_id: int, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    r = await db.get(DesignImage, image_id)
    if r is None or r.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="画像が見つかりません")
    try:
        os.remove(r.path)
    except OSError:
        pass
    # 配色に残った背景の画像の id も外す。残すと受け取りページの背景が壊れ、配色を保存し直せない（#499）
    for th in (await db.execute(select(Theme).where(Theme.user_id == user.id))).scalars().all():
        if th.tokens and th.tokens.get("bg_image_id") == image_id:
            th.tokens = {k: v for k, v in th.tokens.items() if k != "bg_image_id"}
    await db.delete(r)
    await db.commit()


@router.get("/design-images/{image_id}/file")
async def image_file(image_id: int, db: AsyncSession = Depends(get_db)):
    r = await db.get(DesignImage, image_id)
    if r is None or not os.path.exists(r.path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    path = r.path
    # 依存の後始末は本文を送り終えた後なので、ファイル送信前に接続を返す
    await db.close()
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "public, max-age=86400"})


async def _themes(db, user) -> dict:
    rows = (await db.execute(select(Theme).where(Theme.user_id == user.id))).scalars().all()
    projects = (await db.execute(select(Project.id, Project.theme_id).where(Project.created_by == user.id))).all()
    by_id = {t.id: t for t in rows}
    default = next((t for t in rows if t.is_default), None)
    # 前に消した画像の id が残っていても、編集の画面には渡さない（そのまま保存し直せるように, #499）
    mine = set((await db.execute(select(DesignImage.id).where(DesignImage.user_id == user.id))).scalars().all())

    def shown(tokens):
        if tokens and tokens.get("bg_image_id") and tokens["bg_image_id"] not in mine:
            return {k: v for k, v in tokens.items() if k != "bg_image_id"}
        return tokens
    return {"default": shown(default.tokens) if default else None,
            "projects": {str(pid): shown(by_id[tid].tokens) for pid, tid in projects if tid and tid in by_id},
            "can_theme": can_theme(await tier_of(db, user))}


@router.get("/theme")
async def get_theme(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    return await _themes(db, user)


class ThemeIn(BaseModel):
    tokens: Optional[dict] = None
    project_id: Optional[int] = None


@router.put("/theme")
async def put_theme(data: ThemeIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    await _need_theme(db, user)
    tokens = design.clean_tokens(data.tokens)
    if tokens and tokens.get("bg_image_id"):
        img = await db.get(DesignImage, tokens["bg_image_id"])
        if img is None or img.user_id != user.id:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="背景の画像が見つかりません")
    if data.project_id is None:
        th = (await db.execute(select(Theme).where(Theme.user_id == user.id, Theme.is_default == True))).scalars().first()  # noqa: E712
        if tokens is None:
            if th is not None:
                await db.delete(th)
        elif th is None:
            db.add(Theme(user_id=user.id, is_default=True, tokens=tokens))
        else:
            th.tokens = tokens
    else:
        p = await db.get(Project, data.project_id)
        if p is None or p.created_by != user.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="イベントが見つかりません")
        th = await db.get(Theme, p.theme_id) if p.theme_id else None
        if tokens is None:
            p.theme_id = None  # 既定に従う
            if th is not None:
                await db.delete(th)
        elif th is None:
            th = Theme(user_id=user.id, is_default=False, tokens=tokens, name=p.name[:100])
            db.add(th)
            await db.flush()
            p.theme_id = th.id
        else:
            th.tokens = tokens
    await db.commit()
    return await _themes(db, user)


class IndexIn(BaseModel):
    link_id: Optional[int] = None


@router.get("/me/index-design")
async def get_index_design(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    return {"link_id": user.index_design_link_id, "theme": await _index_theme(db, user)}


@router.put("/me/index-design")
async def put_index_design(data: IndexIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    user.index_design_link_id = data.link_id
    await db.commit()
    return {"link_id": user.index_design_link_id, "theme": await _index_theme(db, user)}


async def _index_theme(db, user) -> Optional[dict]:
    """参加者が登録した受け取りリンク（viewer_receive_links の id）の、配信者・イベントのデザイン。"""
    if not user.index_design_link_id:
        return None
    from app.models.receive_link import ViewerReceiveLink
    from app.models.target import Target
    link = await db.get(ViewerReceiveLink, user.index_design_link_id)
    if link is None or link.user_id != user.id:
        return None
    t = await db.get(Target, link.target_id)
    p = await db.get(Project, t.project_id) if t else None
    owner = await db.get(User, p.created_by) if p else None
    return await design.theme_for(db, owner, p) if owner else None
