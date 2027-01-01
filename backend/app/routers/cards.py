"""結果のカードの設定と共有ページ（2026-11-24 設計案 v13、段 8）。

GET/PUT /api/card-design            カードの設定（テンプレート・縦横・品目が多い時・ウォーターマーク・自分の画像・タグ）と週間予定の画像の設定 sched_*
POST    /api/shared-cards           X 投稿用の共有ページを作る（PNG 2MB まで、90 日で消す、容量に数えない、期限内は 1 人 50 枚まで）
GET     /api/shared-cards/{id}/image  共有ページの画像
GET     /c/{id}                     共有ページ（リンクのプレビュー画像の og・twitter:card）。カード 1 枚とホームへの案内だけ
BILLING_ENABLED が false なら /api の口は 404（画像で共有は今まで通りブラウザだけで出来る）。
"""
import html
import io
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File as Upload, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.middleware.rate_limit import check_rate_limit
from app.models.billing import CardDesign, DesignImage, SharedCard
from app.models.user import User
from app.routers.auth import get_current_user
from app.services.entitlements import billing_enabled, can_pick_tags, can_upload_design, tier_of

router = APIRouter()       # /api
page_router = APIRouter()  # /c/{id}

TEMPLATES = ("ribbon", "knight", "ticket")
RATIOS = ("wide", "tall", "square")
DENSE = ("A", "B", "C", "D")
TAG_PRESETS = ("ガチャボックス", "ガチャ結果", "IRIAM", "配信")
MAX_PNG = 2 * 1024 * 1024


def _need() -> None:
    if not billing_enabled():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")


def public_base() -> str:
    return (settings.OAUTH_REDIRECT_BASE or settings.FRONTEND_URL).rstrip("/")


DEFAULT = {"template": "ribbon", "ratio": "wide", "dense": "A", "watermark_show": True, "watermark_text": None,
           "image_id": None, "use_theme": True, "tags": ["ガチャボックス"],
           "sched_ratio": "wide", "sched_watermark_show": True, "sched_image_id": None}
SCHED_KEYS = ("sched_ratio", "sched_watermark_show", "sched_image_id")  # 週間予定の画像（#392）。500 の扱いはカードと同じ


async def _out(db, user, row) -> dict:
    tier = await tier_of(db, user)
    d = dict(DEFAULT)
    if row is not None:
        d.update({k: v for k, v in (row.tokens or {}).items() if k in DEFAULT})
        d["template"], d["image_id"] = row.template, row.image_id
    if not can_upload_design(tier):  # 500 だけの物は、切れたら使わない（値は残す）
        d.update(watermark_show=True, watermark_text=None, image_id=None,
                 sched_watermark_show=True, sched_image_id=None)
    if not can_pick_tags(tier):
        d["tags"] = ["ガチャボックス"]
    img = await db.get(DesignImage, d["image_id"]) if d["image_id"] else None
    sched_img = await db.get(DesignImage, d["sched_image_id"]) if d["sched_image_id"] else None
    if sched_img is None or sched_img.user_id != user.id:  # tokens の id は FK が無い。消した画像は未選択にして、そのまま保存し直せるようにする
        sched_img, d["sched_image_id"] = None, None
    return {**d, "image_url": f"/api/design-images/{img.id}/file" if img else None,
            "sched_image_url": f"/api/design-images/{sched_img.id}/file" if sched_img else None, "tier": tier,
            "can_upload_design": can_upload_design(tier), "can_pick_tags": can_pick_tags(tier), "tag_presets": list(TAG_PRESETS)}


@router.get("/card-design")
async def get_card_design(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    row = (await db.execute(select(CardDesign).where(CardDesign.user_id == user.id))).scalars().first()
    return await _out(db, user, row)


class CardDesignIn(BaseModel):
    template: str = "ribbon"
    ratio: str = "wide"
    dense: str = "A"
    watermark_show: bool = True
    watermark_text: str | None = None
    image_id: int | None = None
    use_theme: bool = True
    tags: list[str] = ["ガチャボックス"]
    sched_ratio: str = "wide"
    sched_watermark_show: bool = True
    sched_image_id: int | None = None


@router.put("/card-design")
async def put_card_design(data: CardDesignIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    _need()
    if data.template not in TEMPLATES or data.ratio not in RATIOS or data.dense not in DENSE \
            or data.sched_ratio not in RATIOS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="カードの設定が正しくありません")
    tier = await tier_of(db, user)
    pro = can_upload_design(tier)
    if not pro and (not data.watermark_show or data.watermark_text or data.image_id
                    or not data.sched_watermark_show or data.sched_image_id):
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="ウォーターマークの変更と画像のアップロードは 500 円プランから利用できます")
    for image_id in (data.image_id, data.sched_image_id):
        if image_id:
            img = await db.get(DesignImage, image_id)
            if img is None or img.user_id != user.id:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="画像が見つかりません")
    wt = (data.watermark_text or "").strip()[:40] or None
    row = (await db.execute(select(CardDesign).where(CardDesign.user_id == user.id))).scalars().first()
    # 予定の画像だけの保存は、カードの列と値に触れない（切れた人の GET は 500 の値を伏せるので、丸ごと置き換えると消える）
    if row is not None and data.model_fields_set and data.model_fields_set <= set(SCHED_KEYS):
        row.tokens = {**(row.tokens or {}), **{k: getattr(data, k) for k in data.model_fields_set}}
        await db.commit()
        return await _out(db, user, row)
    if row is None:
        row = CardDesign(user_id=user.id)
        db.add(row)
    # 切れたプランの値は、GET が伏せて返した既定値で上書きせずに残す（プランが戻った時に使う、#408）
    old = row.tokens or {}
    tags = [t for t in data.tags if t in TAG_PRESETS][:4] if can_pick_tags(tier) else old.get("tags", ["ガチャボックス"])
    tokens = {"ratio": data.ratio, "dense": data.dense, "watermark_show": data.watermark_show, "watermark_text": wt,
              "use_theme": data.use_theme, "tags": tags}
    if pro:
        row.image_id = data.image_id
    else:
        tokens.update({k: old[k] for k in ("watermark_show", "watermark_text") if k in old})
    # 週間予定の画像の設定（#392）。送らない保存では今の値を残し、切れた間は伏せ値で上書きしない
    sched = {k: v for k, v in old.items() if k in SCHED_KEYS and k not in data.model_fields_set}
    sched.update({k: getattr(data, k) for k in SCHED_KEYS if k in data.model_fields_set and (pro or k == "sched_ratio")})
    row.template, row.tokens = data.template, {**tokens, **sched}
    await db.commit()
    return await _out(db, user, row)


def _dir() -> str:
    d = os.path.join(settings.UPLOAD_DIR, "shared")
    os.makedirs(d, exist_ok=True)
    return d


def _aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


async def purge_expired(db: AsyncSession) -> int:
    now = datetime.now(timezone.utc)
    rows = (await db.execute(select(SharedCard).where(SharedCard.expires_at < now))).scalars().all()
    for r in rows:
        try:
            os.remove(r.file_path)
        except OSError:
            pass
    if rows:
        await db.execute(delete(SharedCard).where(SharedCard.id.in_([r.id for r in rows])))
        await db.commit()
    return len(rows)


async def _check_limit(db: AsyncSession, user_id: int) -> None:
    """期限内の共有カードが上限に達していたら断る。古い物を消して入れ替えない（#540）。"""
    live = await db.scalar(select(func.count()).select_from(SharedCard).where(
        SharedCard.user_id == user_id, SharedCard.expires_at >= datetime.now(timezone.utc)))
    mx = settings.SHARED_CARD_MAX_PER_USER
    if live >= mx:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"共有カードは 1 人 {mx} 枚までです。期限の過ぎたカードは数えないため、"
                   f"作ってから {settings.SHARED_CARD_DAYS} 日たつと、その分また作れるようになります。",
        )


@router.post("/shared-cards", status_code=status.HTTP_201_CREATED)
async def create_shared(request: Request, file: UploadFile = Upload(...), title: str | None = None,
                        user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    from PIL import Image, UnidentifiedImageError
    _need()
    await check_rate_limit(
        request, settings.SHARED_CARD_RATE_LIMIT_PER_HOUR, "shared_card", window=3600, ident=str(user.id)
    )
    await purge_expired(db)  # 期限の過ぎた物はここで消す（作るたびに）
    await _check_limit(db, user.id)
    data = await file.read(MAX_PNG + 1)
    if len(data) > MAX_PNG:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="画像は 2MB までです")
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="PNG の画像を送ってください")
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format != "PNG":
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="PNG の画像を送ってください")
            im.verify()
        with Image.open(io.BytesIO(data)) as im:
            im.load()
            im = im.convert("RGBA") if im.mode in ("RGBA", "LA", "P") else im.convert("RGB")
            clean = Image.new(im.mode, im.size)  # メタデータ等を持たない新しい PNG に写す
            clean.paste(im)
            buf = io.BytesIO()
            clean.save(buf, "PNG")
            png_bytes = buf.getvalue()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="PNG の画像を送ってください")
    cid = secrets.token_urlsafe(12)
    path = os.path.join(_dir(), f"{cid}.png")
    with open(path, "wb") as f:
        f.write(png_bytes)
    now = datetime.now(timezone.utc)
    db.add(SharedCard(id=cid, user_id=user.id, file_path=path, title=(title or "").strip()[:200] or None,
                      created_at=now, expires_at=now + timedelta(days=settings.SHARED_CARD_DAYS)))
    await db.commit()
    return {"id": cid, "url": f"{public_base()}/c/{cid}"}


async def _live(db, cid: str) -> SharedCard:
    r = await db.get(SharedCard, cid) if cid and len(cid) <= 32 else None
    if r is None or _aware(r.expires_at) < datetime.now(timezone.utc) or not os.path.exists(r.file_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    return r


@router.get("/shared-cards/{cid}/image")
async def shared_image(cid: str, db: AsyncSession = Depends(get_db)):
    r = await _live(db, cid)
    return FileResponse(r.file_path, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


PAGE = """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<meta property="og:type" content="website"><meta property="og:site_name" content="ガチャボックス">
<meta property="og:title" content="{title}"><meta property="og:image" content="{img}"><meta property="og:url" content="{url}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{title}"><meta name="twitter:image" content="{img}">
<meta name="robots" content="noindex">
<style>
:root{{color-scheme:light dark;--bg:#fafafa;--fg:#18181b;--mut:#52525b;--pri:#e11d48;--on:#fff}}
@media (prefers-color-scheme:dark){{:root{{--bg:#0b0b0e;--fg:#f4f4f5;--mut:#a1a1aa;--pri:#fb7185;--on:#1a0710}}}}
*{{box-sizing:border-box}}body{{margin:0;min-height:100dvh;display:grid;place-items:center;background:var(--bg);color:var(--fg);
font:16px/1.6 "Hiragino Sans","Noto Sans JP","Yu Gothic UI",system-ui,sans-serif}}
main{{width:min(1200px,100%);padding:24px;display:grid;gap:20px;justify-items:center}}
img{{max-width:100%;max-height:78dvh;height:auto;border-radius:16px;box-shadow:0 8px 30px rgb(0 0 0/.12)}}
h1{{font-size:18px;margin:0}}a{{display:inline-flex;align-items:center;min-height:48px;padding:0 24px;border-radius:12px;
background:var(--pri);color:var(--on);font-weight:700;text-decoration:none}}a:focus-visible{{outline:3px solid var(--fg);outline-offset:3px}}
p{{margin:0;color:var(--mut);font-size:14px}}
</style></head><body><main><img src="{img}" alt="{title}"><h1>{title}</h1><p>配信者のためのガチャツール</p>
<a href="{home}">ガチャボックスを見る</a></main></body></html>"""


@page_router.get("/c/{cid}", response_class=HTMLResponse)
async def shared_page(cid: str, db: AsyncSession = Depends(get_db)):
    r = await _live(db, cid)
    base = public_base()
    t = html.escape(r.title or "ガチャの結果")
    return HTMLResponse(PAGE.format(title=t, img=f"{base}/api/shared-cards/{r.id}/image", url=f"{base}/c/{r.id}", home=f"{base}/"),
                        headers={"Cache-Control": "public, max-age=300"})
