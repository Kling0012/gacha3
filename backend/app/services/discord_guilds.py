"""配信者がつないだ Discord のサーバー（複数、2026-11-22）。前の形（users の列に 1 つ）からの移しもここ。"""
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.discord_guild import DiscordGuild
from app.models.listener import Listener
from app.models.user import User


async def guilds_of(db: AsyncSession, u: User) -> list[DiscordGuild]:
    """つないだ順。前の形の列にだけあるサーバーは、ここで 1 行に移す（列は消さない）。
    前の形の列は、そのサーバーの行と同じ値を持つ写し（どちらから変えても合う）。"""
    rows = list((await db.scalars(select(DiscordGuild).where(DiscordGuild.owner_id == u.id).order_by(DiscordGuild.id))).all())
    legacy = next((g for g in rows if u.discord_guild_id and g.guild_id == u.discord_guild_id), None)
    if legacy is not None:
        legacy.category_ids = u.discord_category_ids
        legacy.name = u.discord_guild_name or legacy.name
    elif u.discord_guild_id:
        g = DiscordGuild(owner_id=u.id, guild_id=u.discord_guild_id, name=u.discord_guild_name, category_ids=u.discord_category_ids)
        db.add(g)
        await db.flush()
        rows.insert(0, g)
    return rows


async def find(db: AsyncSession, u: User, guild_id: Optional[str]) -> Optional[DiscordGuild]:
    """guild_id が無ければ最初のサーバー（古い口・1 つだけの人）。"""
    gs = await guilds_of(db, u)
    if guild_id is None:
        return gs[0] if gs else None
    return next((g for g in gs if g.guild_id == guild_id), None)


async def remove(db: AsyncSession, u: User, g: DiscordGuild, only_one: bool) -> None:
    """外す: その行と、そのサーバーのチャンネルへの送り先（チャンネル自体は消さない）。
    サーバーの分からない前の送り先は、最後の 1 つを外すときに外す。"""
    for lis in (await db.scalars(select(Listener).where(Listener.owner_id == u.id, Listener.discord_channel_id.is_not(None)))).all():
        if lis.discord_guild_id == g.guild_id or (lis.discord_guild_id is None and only_one):
            lis.discord_channel_id = lis.discord_guild_id = lis.discord_last_error = None
    if u.discord_guild_id == g.guild_id:
        u.discord_guild_id = u.discord_guild_name = None
        u.discord_category_ids = None
    await db.delete(g)
