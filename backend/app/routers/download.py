"""
Download router for file distribution downloads.
Target-based download system.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
import os
import urllib.parse
from datetime import datetime, timezone
from typing import Optional

from app.database import get_db
from app.middleware.rate_limit import check_rate_limit
from app.config import settings
from app.services.download import (
    build_download_info_response,
    get_files_for_target,
    get_target_by_dl_token,
    mark_target_info_opened,
    prepare_target_download,
)
from app.services.gacha_engine import get_all_gacha_history_for_target, history_rolls_page
from app.services.file_upload import get_file_by_id
from app.services.profile import profile_with_next_stream, render_icon
from app.services.schedule import next_public_stream


router = APIRouter()


@router.get("/{dl_token}")
async def download_target_files(
    dl_token: str,
    request: Request,
    gacha_set_id: Optional[int] = Query(None, description="ガチャセットIDで絞り込み"),
    db: AsyncSession = Depends(get_db)
):
    """
    Download files using a target's download token.

    This endpoint is public (no authentication required) but requires a valid token.
    Downloads all non-text files won by the target.
    Pass gacha_set_id to download only files from a specific gacha set.
    """
    await check_rate_limit(request, settings.DOWNLOAD_RATE_LIMIT_PER_MINUTE, "download")

    result = await prepare_target_download(db, dl_token, gacha_set_id=gacha_set_id)

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="無効なダウンロードリンクです"
        )

    zip_stream = result["zip_stream"]
    filename = result["filename"]

    encoded_filename = urllib.parse.quote(filename)
    return StreamingResponse(
        zip_stream,
        media_type="application/zip",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}",
        }
    )


@router.get("/{dl_token}/info")
async def get_download_info(
    dl_token: str,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Get information about a target's download.

    Returns information about what files are available for download.
    """
    await check_rate_limit(request, settings.DOWNLOAD_RATE_LIMIT_PER_MINUTE, "download-info")

    target = await get_target_by_dl_token(db, dl_token)

    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="無効なダウンロードリンクです"
        )

    files = await get_files_for_target(db, target.id)

    response = build_download_info_response(
        target=target,
        project=target.project,
        streamer=target.project.owner,
        files=files,
    )
    from app.services.receive_page import page_extras
    response.update(await page_extras(db, target.project.owner, target.project))
    if target.expires_at is not None:  # ログインなしの受け取りリンクの期限（#389）。受け取りページに日付で出す
        from app.services.guest_links import iso
        response["expires_at"] = iso(target.expires_at)
    if not target.is_archived:
        owner = target.project.owner
        nxt = (await next_public_stream(db, owner.id, datetime.now(timezone.utc))
               if owner.profile_show_next else None)
        profile = profile_with_next_stream(owner, dl_token, nxt)
        if profile:
            response["profile"] = profile
        await mark_target_info_opened(db, target)
    return response


@router.get("/{dl_token}/icon")
async def get_streamer_icon(dl_token: str, request: Request, db: AsyncSession = Depends(get_db)):
    """配信者欄のアイコン（#390）。有効な受け取りリンクを持つ人にだけ、縮めた画像を返す。"""
    await check_rate_limit(request, settings.DOWNLOAD_RATE_LIMIT_PER_MINUTE, "download-icon")
    target = await get_target_by_dl_token(db, dl_token)
    owner = target.project.owner if target and not target.is_archived else None
    f = await get_file_by_id(db, owner.profile_icon_file_id, owner_id=owner.id) if owner and owner.profile_icon_file_id else None
    if f is None or f.file_type != "file" or not os.path.exists(f.file_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="画像が見つかりません")
    try:
        data = await run_in_threadpool(render_icon, f.file_path)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="画像が見つかりません")
    return Response(data, media_type="image/webp", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/{dl_token}/gacha-history")
async def get_gacha_history(
    dl_token: str,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Get gacha roll history for a target using download token.
    
    This endpoint is public (no authentication required) but requires a valid token.
    Returns all gacha roll history for this target across all gacha sets.
    """
    await check_rate_limit(request, settings.DOWNLOAD_RATE_LIMIT_PER_MINUTE, "gacha-history")

    target = await get_target_by_dl_token(db, dl_token)

    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="無効なダウンロードリンクです"
        )

    if target.is_archived:
        return {
            "target_name": target.archived_name,
            "is_archived": True,
            "sets": []
        }

    history = await get_all_gacha_history_for_target(db, target.id)

    return {
        "target_name": target.name,
        "is_archived": False,
        "sets": history
    }


@router.get("/{dl_token}/gacha-history/rolls")
async def get_gacha_history_rolls(
    dl_token: str,
    request: Request,
    gacha_set_id: int = Query(...),
    kind: str = Query("all", pattern="^(all|win|lose|pity)$"),
    offset: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    """引いた履歴の続き（#167）。gacha-history は 1 ガチャ 200 行まで返し、残りはここから offset で取る。
    kind で当たり・ハズレ・天井だけにも絞れる（受け取りページのタブ）。"""
    await check_rate_limit(request, settings.DOWNLOAD_RATE_LIMIT_PER_MINUTE, "gacha-history-rolls")
    target = await get_target_by_dl_token(db, dl_token)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="無効なダウンロードリンクです")
    if target.is_archived:
        return {"rolls": [], "next_offset": None}
    rolls, nxt = await history_rolls_page(db, target.id, gacha_set_id, kind, offset, limit)
    return {"rolls": rolls, "next_offset": nxt}


@router.get("/{dl_token}/file/{file_id}")
async def download_single_file(
    dl_token: str,
    file_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Download a single file using a target's download token.
    The file must belong to the target (via gacha or common files).
    """
    from fastapi.responses import FileResponse
    import os

    # 再生の Range 要求も保存と同じ枠で数える。bytes=0- はファイル全体を返せるので、Range の有無で上限を緩めない（#386）
    await check_rate_limit(request, settings.DOWNLOAD_RATE_LIMIT_PER_MINUTE, "download")

    target = await get_target_by_dl_token(db, dl_token)
    if not target or target.is_archived:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="無効なダウンロードリンクです"
        )

    # Verify the file belongs to this target
    files = await get_files_for_target(db, target.id)
    file_obj = next((f for f in files if f.id == file_id), None)

    if not file_obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ファイルが見つかりません"
        )

    file_path = file_obj.file_path
    if not os.path.exists(file_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ファイルが見つかりません"
        )

    encoded_filename = urllib.parse.quote(file_obj.original_name)
    # 依存の後始末は本文を送り終えた後なので、先に接続を返す。再生は応答が長く開いたままになる（#386）
    await db.close()
    return FileResponse(
        path=file_path,
        media_type=file_obj.mime_type or "application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}",
        }
    )


@router.get("/{dl_token}/file/{file_id}/caption")
async def download_file_caption(
    dl_token: str,
    file_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Serve the WebVTT caption track for a file belonging to a target's download token.
    Public endpoint verified by dl_token ownership and rate limiting.
    """
    from fastapi.responses import FileResponse

    await check_rate_limit(request, settings.DOWNLOAD_RATE_LIMIT_PER_MINUTE, "download")

    target = await get_target_by_dl_token(db, dl_token)
    if not target or target.is_archived:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="無効なダウンロードリンクです"
        )

    files = await get_files_for_target(db, target.id)
    file_obj = next((f for f in files if f.id == file_id), None)

    if not file_obj or not file_obj.caption_path or not os.path.exists(file_obj.caption_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="字幕ファイルが見つかりません"
        )

    caption_path = file_obj.caption_path
    await db.close()
    return FileResponse(
        path=caption_path,
        media_type="text/vtt; charset=utf-8",
    )
