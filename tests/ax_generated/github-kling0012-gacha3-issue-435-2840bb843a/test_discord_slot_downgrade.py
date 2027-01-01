"""プランを下げた後、止めておいた Discord のサーバーが送り先に選ばれないこと (#435)。

5 つのサーバーの最初の 1 つを止めて 2 枠に下げた時、slot_state の active は
止めたサーバーを飛ばして有効な古い順 2 つになる。send_guild・send_feed も
止めたサーバーには結果を送らない。
"""
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.models.billing import Entitlement
from app.models.discord_guild import DiscordGuild
from app.services import discord_bot as bot
from app.services import discord_guilds as guilds

GUILD_IDS = ["9001", "9002", "9003", "9004", "9005"]


@pytest.fixture
def billing_on(monkeypatch):
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)


@pytest.fixture
def bg_session(db_session, monkeypatch):
    """回した後の送信（send_feed）が試験の DB を使うように。"""
    import app.database as database

    @asynccontextmanager
    async def maker():
        yield db_session

    monkeypatch.setattr(database, "async_session_maker", maker)


async def _add_guilds(db, user, enabled):
    db.add_all([
        DiscordGuild(owner_id=user.id, guild_id=gid, name=f"サーバー{gid}", enabled=on)
        for gid, on in zip(GUILD_IDS, enabled)
    ])
    await db.commit()


async def _downgrade_to_free(db, user):
    """500 の権利を切って無料（2 枠）にする。"""
    now = datetime.now(timezone.utc)
    db.add(Entitlement(
        user_id=user.id, tier=500, source="admin",
        starts_at=now - timedelta(days=2), ends_at=now - timedelta(minutes=1),
    ))
    await db.commit()


async def test_slot_state_downgrade_with_stopped_oldest_guild_excludes_it(db_session, test_user, billing_on):
    await _add_guilds(db_session, test_user, [False, True, True, True, True])
    await _downgrade_to_free(db_session, test_user)

    state = await guilds.slot_state(db_session, test_user)

    assert state["active"] == ["9002", "9003"]


async def test_slot_state_downgrade_with_stopped_middle_guild_excludes_it(db_session, test_user, billing_on):
    await _add_guilds(db_session, test_user, [True, False, True, True, True])
    await _downgrade_to_free(db_session, test_user)

    state = await guilds.slot_state(db_session, test_user)

    assert state["active"] == ["9001", "9003"]


async def test_send_guild_downgrade_with_stopped_guild_returns_none(db_session, test_user, test_project, billing_on):
    await _add_guilds(db_session, test_user, [False, True, True, True, True])
    await _downgrade_to_free(db_session, test_user)
    test_project.discord_send_guild_id = "9001"
    await db_session.commit()

    assert await guilds.send_guild(db_session, test_project, test_user) is None


async def test_send_feed_downgrade_with_stopped_guild_does_not_post(
    db_session, test_user, test_project, billing_on, bg_session, monkeypatch
):
    await _add_guilds(db_session, test_user, [False, True, True, True, True])
    await _downgrade_to_free(db_session, test_user)
    test_project.discord_feed_guild_id = "9001"
    test_project.discord_feed_channel_id = "example-channel-9001"
    await db_session.commit()
    posted = []

    async def post_message(channel_id, payload):
        posted.append(channel_id)
        return 200

    monkeypatch.setattr(bot, "post_message", post_message)

    await bot.send_feed(test_project.id, {"content": "example-result"})

    assert posted == []


async def test_slot_state_downgrade_with_all_enabled_selects_oldest_two(db_session, test_user, billing_on):
    await _add_guilds(db_session, test_user, [True, True, True, True, True])
    await _downgrade_to_free(db_session, test_user)

    state = await guilds.slot_state(db_session, test_user)

    assert state["active"] == ["9001", "9002"]
