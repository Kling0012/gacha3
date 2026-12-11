"""プランを下げたとき、利用者が止めた Discord のサーバーに結果を送らないことの試験（issue 435）。"""
from contextlib import asynccontextmanager

import pytest

from app.config import settings
from app.models.discord_guild import DiscordGuild
from app.services import discord_bot
from app.services import discord_guilds as guilds


@pytest.fixture
def billing_on(monkeypatch):
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)


async def _add_guilds(db_session, user, ids, stopped=()):
    for gid in ids:
        db_session.add(DiscordGuild(
            owner_id=user.id,
            guild_id=gid,
            name=f"サーバー{gid}",
            enabled=gid not in stopped,
        ))
    await db_session.commit()


async def test_slot_state_downgrade_excludes_stopped_first_guild(db_session, test_user, billing_on):
    await _add_guilds(db_session, test_user, ["5001", "5002", "5003", "5004", "5005"], stopped={"5001"})

    state = await guilds.slot_state(db_session, test_user)

    assert state["slots"] == 2
    assert "5001" not in state["active"]
    assert state["active"] == ["5002", "5003"]


async def test_slot_state_downgrade_excludes_stopped_middle_guild(db_session, test_user, billing_on):
    await _add_guilds(db_session, test_user, ["5001", "5002", "5003", "5004", "5005"], stopped={"5002"})

    state = await guilds.slot_state(db_session, test_user)

    assert "5002" not in state["active"]
    assert state["active"] == ["5001", "5003"]


async def test_send_guild_does_not_return_stopped_guild(db_session, test_user, test_project, billing_on):
    await _add_guilds(db_session, test_user, ["5001", "5002", "5003", "5004", "5005"], stopped={"5001"})
    test_project.discord_send_guild_id = "5001"
    await db_session.commit()

    assert await guilds.send_guild(db_session, test_project, test_user) is None


async def test_send_feed_does_not_post_to_stopped_guild(db_session, test_user, test_project, billing_on, monkeypatch):
    await _add_guilds(db_session, test_user, ["5001", "5002", "5003", "5004", "5005"], stopped={"5001"})
    test_project.discord_feed_guild_id = "5001"
    test_project.discord_feed_channel_id = "6001"
    await db_session.commit()

    posted = []

    async def fake_post_message(channel_id, payload):
        posted.append(channel_id)
        return 200

    monkeypatch.setattr(discord_bot, "post_message", fake_post_message)
    import app.database as database

    @asynccontextmanager
    async def maker():
        yield db_session

    monkeypatch.setattr(database, "async_session_maker", maker)

    await discord_bot.send_feed(test_project.id, {"content": "example-result"})

    assert posted == []


async def test_slot_state_downgrade_all_enabled_keeps_oldest_two(db_session, test_user, billing_on):
    await _add_guilds(db_session, test_user, ["5001", "5002", "5003", "5004", "5005"])

    state = await guilds.slot_state(db_session, test_user)

    assert state["slots"] == 2
    assert state["reselect"] is True
    assert state["active"] == ["5001", "5002"]
