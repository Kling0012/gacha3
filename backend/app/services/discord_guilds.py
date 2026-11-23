"""配信者がつないだ Discord のサーバー（複数、2026-11-22）。前の形（users の列に 1 つ）からの移しもここ。

メンバーの送り先はサーバーごとに 1 つ（listener_discord_channels、2026-11-23 案 A）。
どのサーバーに送るかはプロジェクトが選ぶ（projects.discord_send_guild_id、null = 送らない）。
"""
from typing import Optional

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.discord_guild import DiscordGuild, ListenerDiscordChannel
from app.models.project import Project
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


async def remove(db: AsyncSession, u: User, g: DiscordGuild, only_one: bool = True) -> None:
    """外す: その行と、そのサーバーのチャンネルへの送り先（チャンネル自体は消さない）。
    そのサーバーに送っていたプロジェクトは送らない状態に戻す（つなぎ直しても勝手に送り始めない）。"""
    from app.models.listener import Listener
    lids = select(Listener.id).where(Listener.owner_id == u.id)
    await db.execute(delete(ListenerDiscordChannel).where(ListenerDiscordChannel.guild_id == g.guild_id, ListenerDiscordChannel.listener_id.in_(lids)))
    await db.execute(update(Project).where(Project.created_by == u.id, Project.discord_send_guild_id == g.guild_id).values(discord_send_guild_id=None))
    if u.discord_guild_id == g.guild_id:
        u.discord_guild_id = u.discord_guild_name = None
        u.discord_category_ids = None
    await db.delete(g)


async def channels_of(db: AsyncSession, listener_ids: list) -> dict[int, dict[str, ListenerDiscordChannel]]:
    """メンバーごとの {サーバー: 送り先}。"""
    if not listener_ids:
        return {}
    out: dict[int, dict[str, ListenerDiscordChannel]] = {}
    for c in (await db.scalars(select(ListenerDiscordChannel).where(ListenerDiscordChannel.listener_id.in_(listener_ids))
                               .order_by(ListenerDiscordChannel.id))).all():
        out.setdefault(c.listener_id, {})[c.guild_id] = c
    return out


async def channel_of(db: AsyncSession, listener_id: int, guild_id: Optional[str]) -> Optional[ListenerDiscordChannel]:
    if not guild_id:
        return None
    return await db.scalar(select(ListenerDiscordChannel).where(
        ListenerDiscordChannel.listener_id == listener_id, ListenerDiscordChannel.guild_id == guild_id))


async def set_channel(db: AsyncSession, listener_id: int, guild_id: str, channel_id: Optional[str]) -> Optional[ListenerDiscordChannel]:
    """そのサーバーでの送り先を置き換える。channel_id が None なら外す。"""
    row = await channel_of(db, listener_id, guild_id)
    if channel_id is None:
        if row is not None:
            await db.delete(row)
        return None
    if row is None:
        row = ListenerDiscordChannel(listener_id=listener_id, guild_id=guild_id, channel_id=channel_id)
        db.add(row)
    else:
        if row.channel_id != channel_id:
            row.last_sent_at = None
        row.channel_id, row.last_error = channel_id, None
    await db.flush()
    return row


async def send_guild(db: AsyncSession, p: Project, u: User) -> Optional[str]:
    """プロジェクトが結果を送るサーバー。選んでいない・もう外したサーバーなら None。"""
    if not p.discord_send_guild_id:
        return None
    return p.discord_send_guild_id if any(g.guild_id == p.discord_send_guild_id for g in await guilds_of(db, u)) else None


async def move_channels(db: AsyncSession, keep_id: int, other_id: int) -> None:
    """まとめるとき: keep に無いサーバーの送り先だけ other から引き継ぐ。残りは外す。"""
    mine = await channels_of(db, [keep_id, other_id])
    have = set(mine.get(keep_id, {}))
    for gid, c in mine.get(other_id, {}).items():
        if gid in have:
            await db.delete(c)
        else:
            c.listener_id = keep_id
    await db.flush()
