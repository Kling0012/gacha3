"""Discord の有効にできるサーバーの数（2026-11-24 有料化: 無料 2・300 は 3・500 は 5）。Discord の API は差し替える。"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.config import settings
from app.models.billing import Entitlement
from app.models.discord_guild import DiscordGuild
from app.models.project import Project
from app.models.user import User
from app.services import discord_bot as bot
from app.services import discord_guilds as guilds

GIDS = {"a": "9001", "b": "9002", "c": "9003", "d": "9004"}


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(settings, "DISCORD_BOT_TOKEN", "t-test")
    monkeypatch.setattr(settings, "DISCORD_CLIENT_ID", "123")
    monkeypatch.setattr(settings, "DISCORD_CLIENT_SECRET", "s-test")

    async def req(method, path, *, json_body=None, form=None, bot=True):
        if path == "/oauth2/token":
            gid = GIDS.get(form["code"])
            return (200, {"guild": {"id": gid, "name": f"サーバー{gid}"}}) if gid else (400, {})
        return 404, None
    monkeypatch.setattr(bot, "_request", req)


@pytest.fixture
def billing_on(monkeypatch):
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)


def _h(t):
    return {"Authorization": f"Bearer {t}"}


async def _link(client, h, code):
    from urllib.parse import unquote
    st = (await client.get("/api/discord", headers=h)).json()["invite_url"].split("state=")[1].split("&")[0]
    return await client.post("/api/discord/link", json={"code": code, "state": unquote(st)}, headers=h)


async def test_flag_off_no_limit(client, test_user_token, fake):
    h = _h(test_user_token)
    for c in "abc":
        await _link(client, h, c)
    st = (await client.get("/api/discord", headers=h)).json()
    assert st["slots"] is None and all(g["enabled"] and g["active"] for g in st["guilds"])


async def test_third_guild_comes_in_disabled_and_402(client, test_user_token, fake, billing_on):
    h = _h(test_user_token)
    for c in "abc":
        assert (await _link(client, h, c)).status_code == 200
    st = (await client.get("/api/discord", headers=h)).json()
    assert st["slots"] == 2 and [g["enabled"] for g in st["guilds"]] == [True, True, False]
    r = await client.put("/api/discord/guilds/9003", json={"enabled": True}, headers=h)
    assert r.status_code == 402
    assert (await client.put("/api/discord/guilds/9001", json={"enabled": False}, headers=h)).status_code == 200
    st = (await client.put("/api/discord/guilds/9003", json={"enabled": True}, headers=h)).json()
    assert [g["active"] for g in st["guilds"]] == [False, True, True]


async def test_disabled_guild_not_sent_and_not_selectable(client, test_user_token, test_user, test_project, db_session, fake, billing_on):
    h = _h(test_user_token)
    for c in "abc":
        await _link(client, h, c)
    r = await client.put(f"/api/projects/{test_project.id}/discord/guild", json={"guild_id": "9003"}, headers=h)
    assert r.status_code == 400
    test_project.discord_send_guild_id = "9003"  # 前に選んでいた物
    await db_session.commit()
    assert await guilds.send_guild(db_session, test_project, test_user) is None
    test_project.discord_send_guild_id = "9001"
    assert await guilds.send_guild(db_session, test_project, test_user) == "9001"


async def test_downgrade_oldest_two_until_reselect(client, test_user_token, test_user, test_project, db_session, fake, billing_on):
    now = datetime.now(timezone.utc)
    e = Entitlement(user_id=test_user.id, tier=500, source="admin", starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=1))
    db_session.add(e)
    await db_session.commit()
    h = _h(test_user_token)
    for c in "abcd":
        await _link(client, h, c)
    st = (await client.get("/api/discord", headers=h)).json()
    assert st["slots"] == 5 and all(g["active"] for g in st["guilds"])
    e.ends_at = now - timedelta(minutes=1)  # 切れた
    await db_session.commit()
    st = (await client.get("/api/discord", headers=h)).json()
    assert st["reselect"] is True and [g["active"] for g in st["guilds"]] == [True, True, False, False]
    test_project.discord_send_guild_id = "9004"
    await db_session.commit()
    assert await guilds.send_guild(db_session, test_project, test_user) is None
    # 選び直し: 1 つ有効にするとほかは全部いったん無効
    st = (await client.put("/api/discord/guilds/9004", json={"enabled": True}, headers=h)).json()
    assert st["reselect"] is False and [g["enabled"] for g in st["guilds"]] == [False, False, False, True]
    assert await guilds.send_guild(db_session, test_project, test_user) == "9004"
