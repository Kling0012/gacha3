"""Discord のサーバーを複数つなぐ・メンバーの送り先の一覧（2026-11-22 利用者「複数」「OK」）。Discord の API は差し替える。"""
import pytest
from sqlalchemy import select

from app.config import settings
from app.models.discord_guild import DiscordGuild
from app.models.listener import Listener
from app.services import discord_bot as bot

G1, G2 = "9001", "9002"
CH = {
    G1: [{"id": "50", "type": 4, "name": "個人"}, {"id": "51", "type": 0, "name": "みるく", "parent_id": "50"}],
    G2: [{"id": "70", "type": 4, "name": "部屋"}, {"id": "71", "type": 0, "name": "あお", "parent_id": "70"}],
}


@pytest.fixture
def fake2(monkeypatch):
    monkeypatch.setattr(settings, "DISCORD_BOT_TOKEN", "t-test")
    monkeypatch.setattr(settings, "DISCORD_CLIENT_ID", "123")
    monkeypatch.setattr(settings, "DISCORD_CLIENT_SECRET", "s-test")
    sent = []

    async def req(method, path, *, json_body=None, form=None, bot=True):
        if path == "/oauth2/token":
            gid = {"a": G1, "b": G2}.get(form["code"])
            return (200, {"guild": {"id": gid, "name": f"サーバー{gid}"}}) if gid else (400, {})
        for gid, chans in CH.items():
            if path == f"/guilds/{gid}/channels" and method == "GET":
                return 200, chans
            if path == f"/guilds/{gid}/channels" and method == "POST":
                return 201, {"id": "88", "name": json_body["name"], "type": 0}
        if path == "/users/@me":
            return 200, {"id": "777"}
        if path.startswith("/channels/") and path.endswith("/messages"):
            sent.append((path.split("/")[2], json_body))
            return (403, {}) if path.split("/")[2] == "71" else (200, {"id": "1"})
        return 404, None

    monkeypatch.setattr(bot, "_request", req)
    return sent


def _h(t):
    return {"Authorization": f"Bearer {t}"}


async def _link(client, h, code):
    st = (await client.get("/api/discord", headers=h)).json()["invite_url"].split("state=")[1].split("&")[0]
    from urllib.parse import unquote
    return await client.post("/api/discord/link", json={"code": code, "state": unquote(st)}, headers=h)


async def test_two_guilds_members_test_and_unlink_one(client, test_user_token, db_session, fake2):
    h = _h(test_user_token)
    assert (await _link(client, h, "a")).status_code == 200
    assert (await _link(client, h, "b")).status_code == 200
    assert (await _link(client, h, "a")).status_code == 200  # 招待し直しても増えない
    st = (await client.get("/api/discord", headers=h)).json()
    assert [g["id"] for g in st["guilds"]] == [G1, G2] and st["guild"]["id"] == G1 and st["send_link"] is True
    # サーバーごとのチャンネル・カテゴリ
    assert [c["id"] for c in (await client.get(f"/api/discord/channels?guild_id={G2}", headers=h)).json()["channels"]] == ["71"]
    assert (await client.put("/api/discord/settings", json={"guild_id": G2, "category_ids": ["70"]}, headers=h)).json()["category_ids"] == ["70"]
    assert (await client.put("/api/discord/settings", json={"guild_id": G2, "category_ids": ["50"]}, headers=h)).status_code == 422
    # 2 つ目のサーバーで作る、1 つ目のサーバーの既存を選ぶ
    a = (await client.post("/api/listeners", json={"name": "あお", "discord": {"create": True, "guild_id": G2}}, headers=h)).json()
    m = (await client.post("/api/listeners", json={"name": "みるく", "discord": {"channel_id": "51", "guild_id": G1}}, headers=h)).json()
    assert (await client.post("/api/listeners", json={"name": "x", "discord": {"channel_id": "71", "guild_id": G1}}, headers=h)).status_code == 422
    await client.post("/api/listeners", json={"name": "そら"}, headers=h)
    items = {i["name"]: i for i in (await client.get("/api/discord/members", headers=h)).json()["items"]}  # 既定は最初のサーバー
    assert items["あお"]["channel_id"] is None
    g2 = {i["name"]: i for i in (await client.get(f"/api/discord/members?guild_id={G2}", headers=h)).json()["items"]}
    assert g2["あお"]["guild_id"] == G2 and g2["あお"]["channel_id"] == "88" and g2["みるく"]["channel_id"] is None
    assert items["みるく"]["guild_name"] == f"サーバー{G1}" and items["みるく"]["channel_name"] == "みるく"
    assert items["そら"]["channel_id"] is None
    # テスト送信: 届いた・届かなかったが一覧に残る
    assert (await client.post(f"/api/discord/members/{m['id']}/test", headers=h)).json() == {"ok": True, "error": None}
    assert (await client.put(f"/api/discord/members/{a['id']}", json={"discord": {"channel_id": "71", "guild_id": G2}}, headers=h)).json()["channel_id"] == "71"
    r = (await client.post(f"/api/discord/members/{a['id']}/test?guild_id={G2}", headers=h)).json()
    assert r["ok"] is False and r["error"]
    items = {i["name"]: i for i in (await client.get("/api/discord/members", headers=h)).json()["items"]}
    g2 = {i["name"]: i for i in (await client.get(f"/api/discord/members?guild_id={G2}", headers=h)).json()["items"]}
    assert items["みるく"]["last_sent_at"] and g2["あお"]["last_error"]
    # 2 つ目のサーバーを外すと、そのサーバーの送り先だけ外れる
    assert (await client.delete(f"/api/discord/guilds/{G2}", headers=h)).status_code == 204
    items = {i["name"]: i for i in (await client.get("/api/discord/members", headers=h)).json()["items"]}
    assert items["あお"]["channel_id"] is None and items["みるく"]["channel_id"] == "51"
    assert [g["id"] for g in (await client.get("/api/discord", headers=h)).json()["guilds"]] == [G1]


async def test_other_owner_cannot_touch_members(client, test_user_token, test_other_user_token, fake2):
    h = _h(test_user_token)
    await _link(client, h, "a")
    m = (await client.post("/api/listeners", json={"name": "みるく", "discord": {"channel_id": "51"}}, headers=h)).json()
    o = _h(test_other_user_token)
    assert (await client.put(f"/api/discord/members/{m['id']}", json={"discord": None}, headers=o)).status_code == 404
    assert (await client.post(f"/api/discord/members/{m['id']}/test", headers=o)).status_code == 404
    assert (await client.get("/api/discord/members", headers=o)).json()["items"] == []


async def test_legacy_single_guild_is_adopted(client, test_user_token, test_user, db_session, fake2):
    """前の形（users の列に 1 つ）のままの配信者も、そのサーバーが 1 行として出る。"""
    test_user.discord_guild_id, test_user.discord_guild_name, test_user.discord_category_ids = G1, "前の", ["50"]
    await db_session.commit()
    st = (await client.get("/api/discord", headers=_h(test_user_token))).json()
    assert st["guilds"] == [{"id": G1, "name": "前の", "category_ids": ["50"], "visible_category_ids": None, "can_create": True, "enabled": True, "active": True}] and st["can_create"] is True
    assert len((await db_session.scalars(select(DiscordGuild))).all()) == 1


async def test_send_link_preference(client, test_user_token, test_project, db_session, fake2, monkeypatch):
    h = _h(test_user_token)
    await _link(client, h, "a")
    assert (await client.put(f"/api/projects/{test_project.id}/discord/guild", json={"guild_id": G1}, headers=h)).json() == {"guild_id": G1}
    t = (await client.post(f"/api/projects/{test_project.id}/targets", json={"name": "みるく", "discord": {"channel_id": "51"}}, headers=h)).json()
    import app.database as database
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def maker():
        yield db_session
    monkeypatch.setattr(database, "async_session_maker", maker)
    with_link, no_link = {"content": "L"}, {"content": "N"}
    await bot.send_if_set(test_project.id, t["id"], with_link, no_link)
    assert (await client.put("/api/discord/preferences", json={"send_link": False}, headers=h)).json() == {"send_link": False}
    await bot.send_if_set(test_project.id, t["id"], with_link, no_link)
    assert [b["content"] for _, b in fake2] == ["L", "N"]


async def test_visible_categories(client, test_user_token, fake2):
    """チャンネルを選ぶときに表示するカテゴリ（利用者 2026-11-22）。送らなければ変えない、null で全部に戻る。"""
    h = _h(test_user_token)
    await _link(client, h, "a")
    assert (await client.get("/api/discord/channels", headers=h)).json()["visible_category_ids"] is None
    r = (await client.put("/api/discord/settings", json={"category_ids": [], "visible_category_ids": ["50", "none"]}, headers=h)).json()
    assert r["visible_category_ids"] == ["50", "none"]
    # 作るカテゴリだけ保存しても、表示の設定は残る
    await client.put("/api/discord/settings", json={"category_ids": ["50"]}, headers=h)
    st = (await client.get("/api/discord", headers=h)).json()
    assert st["guilds"][0]["visible_category_ids"] == ["50", "none"] and st["guilds"][0]["category_ids"] == ["50"]
    assert (await client.put("/api/discord/settings", json={"category_ids": [], "visible_category_ids": ["70"]}, headers=h)).status_code == 422
    assert (await client.put("/api/discord/settings", json={"category_ids": [], "visible_category_ids": []}, headers=h)).status_code == 422
    r = (await client.put("/api/discord/settings", json={"category_ids": [], "visible_category_ids": None}, headers=h)).json()
    assert r["visible_category_ids"] is None
