"""
Target router for managing gacha recipients.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from pydantic import BaseModel, Field
from app.services import discord
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.target import Target
from typing import List

from app.database import get_db
from app.models.user import User
from app.routers.auth import get_current_user
from app.schemas.target import (
    TargetCreate,
    TargetUpdate,
    TargetResponse,
    TargetListResponse,
    TargetDLPageResponse,
    TargetDLFileResponse,
    TargetDLTextEntryResponse,
    CommonFileAdd,
    CommonFileRemove,
)
from app.services.target import (
    get_project_targets,
    get_target_by_id,
    create_target,
    update_target_name,
    archive_target,
    rotate_target_dl_token,
    get_target_prize_stats,
    get_project_target_pt_totals,
    get_target_dl_page_data,
    add_common_file_to_target,
    remove_common_file_from_target,
)
from app.services.project import is_project_owner

router = APIRouter()


# ============== Target CRUD Endpoints ==============

@router.post("/projects/{project_id}/targets", response_model=TargetResponse, status_code=status.HTTP_201_CREATED)
async def create_new_target(
    project_id: int,
    target_data: TargetCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new target (Project Owner only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはプロジェクトオーナー権限が必要です"
        )

    channel_id = None
    if target_data.discord is not None:
        # 名前の重複を先に確かめる（作れないリスナーのためにチャンネルだけ残さない）
        dup = await db.scalar(select(Target.id).where(Target.project_id == project_id, Target.name == target_data.name, Target.is_archived == False))  # noqa: E712
        if dup:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"「{target_data.name}」は既に存在します。別の名前を使用してください。")
        from app.routers.discord_bot import channel_for_new_target
        channel_id = await channel_for_new_target(db, project_id, target_data.name, target_data.discord)

    target = await create_target(
        db=db,
        project_id=project_id,
        name=target_data.name
    )
    if channel_id:
        target.discord_channel_id = channel_id
        await db.commit()
        await db.refresh(target)

    # Build DL URL
    dl_url = f"/dl/{target.dl_token}"

    return TargetResponse(
        id=target.id,
        project_id=target.project_id,
        name=target.name,
        dl_token=target.dl_token,
        dl_url=dl_url,
        is_archived=target.is_archived,
        archived_at=target.archived_at,
        archived_name=target.archived_name,
        created_at=target.created_at,
        updated_at=target.updated_at,
        prize_count=0,
        file_count=0,
        discord_channel_id=target.discord_channel_id,
    )


@router.get("/projects/{project_id}/targets", response_model=TargetListResponse)
async def list_targets(
    project_id: int,
    include_archived: bool = False,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List all targets for a project.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはプロジェクトオーナー権限が必要です"
        )

    targets = await get_project_targets(db, project_id, include_archived)
    total_pt_spent_by_target = await get_project_target_pt_totals(db, project_id)

    items = []
    for t in targets:
        stats = await get_target_prize_stats(db, t.id)
        dl_url = f"/dl/{t.dl_token}" if not t.is_archived else None

        items.append(TargetResponse(
            id=t.id,
            project_id=t.project_id,
            name=t.name,
            dl_token=t.dl_token,
            dl_url=dl_url,
            is_archived=t.is_archived,
            archived_at=t.archived_at,
            archived_name=t.archived_name,
            receive_last_opened_at=t.receive_last_opened_at,
            created_at=t.created_at,
            updated_at=t.updated_at,
            prize_count=stats["prize_count"],
            file_count=stats["file_count"],
            total_pt_spent=total_pt_spent_by_target.get(t.id, 0),
            discord_channel_id=t.discord_channel_id,
        ))

    return TargetListResponse(items=items, total=len(items))


@router.patch("/projects/{project_id}/targets/{target_id}", response_model=TargetResponse)
async def update_target(
    project_id: int,
    target_id: int,
    target_data: TargetUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Update a target's name (Project Owner only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはプロジェクトオーナー権限が必要です"
        )

    # SECURITY FIX (AUTHZ-VULN-04): Validate target belongs to the specified project
    target = await update_target_name(db, target_id, target_data.name, project_id)

    stats = await get_target_prize_stats(db, target.id)
    dl_url = f"/dl/{target.dl_token}" if not target.is_archived else None

    return TargetResponse(
        id=target.id,
        project_id=target.project_id,
        name=target.name,
        dl_token=target.dl_token,
        dl_url=dl_url,
        is_archived=target.is_archived,
        archived_at=target.archived_at,
        archived_name=target.archived_name,
        created_at=target.created_at,
        updated_at=target.updated_at,
        prize_count=stats["prize_count"],
        file_count=stats["file_count"]
    )


@router.delete("/projects/{project_id}/targets/{target_id}")
async def delete_target(
    project_id: int,
    target_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Archive a target (soft delete) (Project Owner only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはプロジェクトオーナー権限が必要です"
        )

    # SECURITY FIX (AUTHZ-VULN-04): Validate target belongs to the specified project
    target = await archive_target(db, target_id, project_id)

    return {
        "message": "対象者をアーカイブしました",
        "archived_name": target.archived_name,
        "original_name_available": True
    }


@router.post("/projects/{project_id}/targets/{target_id}/rotate-token", response_model=TargetResponse)
async def rotate_token(
    project_id: int,
    target_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Rotate the download token for a target (Project Owner only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはプロジェクトオーナー権限が必要です"
        )

    # SECURITY FIX (AUTHZ-VULN-04): Validate target belongs to the specified project
    target = await rotate_target_dl_token(db, target_id, project_id)

    stats = await get_target_prize_stats(db, target.id)

    return TargetResponse(
        id=target.id,
        project_id=target.project_id,
        name=target.name,
        dl_token=target.dl_token,
        dl_url=f"/dl/{target.dl_token}",
        is_archived=target.is_archived,
        archived_at=target.archived_at,
        archived_name=target.archived_name,
        created_at=target.created_at,
        updated_at=target.updated_at,
        prize_count=stats["prize_count"],
        file_count=stats["file_count"]
    )


# ============== Public DL Page Endpoint ==============

@router.get("/dl/{dl_token}", response_model=TargetDLPageResponse)
async def get_target_dl_page(
    dl_token: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Get target's download page (public, no auth required).
    Shows all files won by this target plus any common files added directly.
    """
    data = await get_target_dl_page_data(db, dl_token)

    files = [
        TargetDLFileResponse(
            id=f["id"],
            original_name=f["original_name"],
            file_size=f["file_size"],
            mime_type=f["mime_type"],
            won_at=f.get("won_at"),
            gacha_set_name=f.get("gacha_set_name"),
            gacha_set_id=f.get("gacha_set_id"),
            tag_id=f.get("tag_id"),
            tag_name=f.get("tag_name"),
            tag_color=f.get("tag_color"),
            is_common=f.get("is_common", False),
            added_at=f.get("added_at"),
        )
        for f in data["files"]
    ]

    text_entries = [
        TargetDLTextEntryResponse(
            id=t["id"],
            original_name=t["original_name"],
            text_content=t["text_content"] or "",
            won_at=t.get("won_at"),
            gacha_set_name=t.get("gacha_set_name"),
            gacha_set_id=t.get("gacha_set_id"),
            tag_id=t.get("tag_id"),
            tag_name=t.get("tag_name"),
            tag_color=t.get("tag_color"),
            is_common=t.get("is_common", False),
            added_at=t.get("added_at"),
        )
        for t in data.get("text_entries", [])
    ]

    common_files = [
        TargetDLFileResponse(
            id=f["id"],
            original_name=f["original_name"],
            file_size=f["file_size"],
            mime_type=f["mime_type"],
            won_at=f.get("won_at"),
            gacha_set_name=f.get("gacha_set_name"),
            gacha_set_id=f.get("gacha_set_id"),
            tag_id=f.get("tag_id"),
            tag_name=f.get("tag_name"),
            tag_color=f.get("tag_color"),
            is_common=True,
            added_at=f.get("added_at"),
        )
        for f in data.get("common_files", [])
    ]

    common_text_entries = [
        TargetDLTextEntryResponse(
            id=t["id"],
            original_name=t["original_name"],
            text_content=t["text_content"] or "",
            won_at=t.get("won_at"),
            gacha_set_name=t.get("gacha_set_name"),
            gacha_set_id=t.get("gacha_set_id"),
            tag_id=t.get("tag_id"),
            tag_name=t.get("tag_name"),
            tag_color=t.get("tag_color"),
            is_common=True,
            added_at=t.get("added_at"),
        )
        for t in data.get("common_text_entries", [])
    ]

    return TargetDLPageResponse(
        target_name=data["target_name"],
        is_archived=data["is_archived"],
        files=files,
        text_entries=text_entries,
        common_files=common_files,
        common_text_entries=common_text_entries,
        total_files=data["total_files"],
        total_size=data["total_size"],
        rates=await _rates_for(db, {x.gacha_set_id for x in files + text_entries if x.gacha_set_id}),
    )


async def _rates_for(db: AsyncSession, set_ids: set) -> list:
    """受け取りページの排出率。配信者が show_rates にしたガチャだけ（#109）。等級は上から、合計 100%。"""
    if not set_ids:
        return []
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from app.models.gacha import GachaPrize, GachaSet
    from app.services.probability_service import calculate_prize_probabilities

    sets = (await db.scalars(
        select(GachaSet).options(selectinload(GachaSet.prizes).selectinload(GachaPrize.tag))
        .where(GachaSet.id.in_(set_ids), GachaSet.show_rates.is_(True))
    )).all()
    out = []
    for gs in sets:
        prizes = list(gs.prizes or [])
        tags = {p.tag.id: p.tag for p in prizes if p.tag is not None}
        prob = calculate_prize_probabilities(gs, prizes, tags)
        rows, by_tag = [], {}
        for p in prizes:
            pct = round(float(prob.get(p.id, 0)) * 100, 3)
            tag = p.tag if not p.is_lose else None
            rows.append({"name": p.name, "tag_name": tag.name if tag else None, "tag_color": tag.color if tag else None,
                         "is_lose": p.is_lose, "percent": pct, "_order": (tag.sort_order if tag else (-2 if p.is_lose else -1))})
            key = tag.name if tag else ("ハズレ" if p.is_lose else None)
            if key:
                t = by_tag.setdefault(key, {"name": key, "color": tag.color if tag else None, "percent": 0.0, "_order": rows[-1]["_order"]})
                t["percent"] = round(t["percent"] + pct, 3)
        rows.sort(key=lambda r: (-r["_order"], -r["percent"], r["name"]))
        tag_rows = sorted(by_tag.values(), key=lambda t: -t["_order"])
        for r in rows + tag_rows:
            r.pop("_order", None)
        out.append({"gacha_set_id": gs.id, "tags": tag_rows, "prizes": rows})
    return out


# ============== Common File Management Endpoints ==============

@router.post("/projects/{project_id}/targets/{target_id}/common-files", response_model=TargetResponse)
async def add_common_file(
    project_id: int,
    target_id: int,
    data: CommonFileAdd,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Add a file to target's common files (Project Owner only).
    This file will appear in a "Common" group on the target's DL page.
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはプロジェクトオーナー権限が必要です"
        )

    target = await add_common_file_to_target(db, target_id, data.file_id, project_id)
    stats = await get_target_prize_stats(db, target.id)

    return TargetResponse(
        id=target.id,
        project_id=target.project_id,
        name=target.name,
        dl_token=target.dl_token,
        dl_url=f"/dl/{target.dl_token}" if not target.is_archived else None,
        is_archived=target.is_archived,
        archived_at=target.archived_at,
        archived_name=target.archived_name,
        created_at=target.created_at,
        updated_at=target.updated_at,
        prize_count=stats["prize_count"],
        file_count=stats["file_count"]
    )


@router.delete("/projects/{project_id}/targets/{target_id}/common-files", response_model=TargetResponse)
async def remove_common_file(
    project_id: int,
    target_id: int,
    data: CommonFileRemove,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Remove a file from target's common files (Project Owner only).
    """
    if not await is_project_owner(db, current_user.id, project_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="この操作にはプロジェクトオーナー権限が必要です"
        )

    target = await remove_common_file_from_target(db, target_id, data.file_id, project_id)
    stats = await get_target_prize_stats(db, target.id)

    return TargetResponse(
        id=target.id,
        project_id=target.project_id,
        name=target.name,
        dl_token=target.dl_token,
        dl_url=f"/dl/{target.dl_token}" if not target.is_archived else None,
        is_archived=target.is_archived,
        archived_at=target.archived_at,
        archived_name=target.archived_name,
        created_at=target.created_at,
        updated_at=target.updated_at,
        prize_count=stats["prize_count"],
        file_count=stats["file_count"]
    )


# ============== Discord（リスナーの個人チャンネルへ結果を送る） ==============

class DiscordWebhookSet(BaseModel):
    webhook_url: str = Field(..., min_length=1, max_length=512)


async def _owned_target(db: AsyncSession, user: User, project_id: int, target_id: int):
    if not await is_project_owner(db, user.id, project_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="この操作にはプロジェクトオーナー権限が必要です")
    target = await get_target_by_id(db, target_id, project_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="リスナーが見つかりません")
    return target


def _discord_state(target) -> dict:
    return {"set": bool(target.discord_webhook_url), "hint": discord.webhook_hint(target.discord_webhook_url)}


@router.get("/projects/{project_id}/targets/{target_id}/discord")
async def get_target_discord(project_id: int, target_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """送り先が設定済みか（URL そのものは返さない）。"""
    return _discord_state(await _owned_target(db, current_user, project_id, target_id))


@router.put("/projects/{project_id}/targets/{target_id}/discord")
async def set_target_discord(project_id: int, target_id: int, data: DiscordWebhookSet, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    target = await _owned_target(db, current_user, project_id, target_id)
    reason = discord.validate_webhook_url(data.webhook_url)
    if reason:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=reason)
    target.discord_webhook_url = data.webhook_url.strip()
    await db.commit()
    return _discord_state(target)


@router.delete("/projects/{project_id}/targets/{target_id}/discord", status_code=status.HTTP_204_NO_CONTENT)
async def delete_target_discord(project_id: int, target_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    target = await _owned_target(db, current_user, project_id, target_id)
    target.discord_webhook_url = None
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/projects/{project_id}/targets/{target_id}/discord/test")
async def test_target_discord(project_id: int, target_id: int, current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """試しに 1 通送る。届かなければ 502。"""
    target = await _owned_target(db, current_user, project_id, target_id)
    if not target.discord_webhook_url:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="送り先がありません")
    dl = discord.full_dl_url(target.dl_token) if not target.is_archived else None
    ok = await discord.send(target.discord_webhook_url, {
        "content": f"{target.name} さんへの送り先を設定しました。ガチャの結果はここに届きます。" + (f"\n{dl}" if dl else ""),
        "allowed_mentions": {"parse": []}, "username": "ガチャボックス",
    })
    if not ok:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Discord に送れませんでした。URL を確かめてください")
    return {"ok": True}
