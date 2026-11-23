"""Discord の複数サーバー（2026-11-23 利用者 案 A）: メンバーはサーバーごとに送り先を持ち、結果を送るサーバーはプロジェクトが選ぶ。
選んでいなければ送らない。Discord の API は差し替える。"""
from contextlib import asynccontextmanager

import pytest

from app.config import settings
from app.models.project import Project
from app.services import discord_bot as bot

G1, G2 = "9001", "9002"
CH = {
    G1: [{"id": "50", "type": 4, "name": "個人"}, {"id": "51", "type": 0, "name": "みるく", "parent_id": "50"}],
    G2: [{"id": "70", "type": 4, "name": "部屋"}, {"id": "71", "type": 0, "name": "みるく2", "parent_id": "70"}],
}


@pytest.fixture
def fake(monkeypatch, db_session):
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
        if path.startswith("/channels/") and path.endswith("/messages"):
            sent.append(path.split("/")[2])
            return 200, {"id": "1"}
        return 404, None

    monkeypatch.setattr(bot, "_request", req)

    @asynccontextmanager
    async def maker():
        yield db_session
    import app.database as database
    monkeypatch.setattr(database, "async_session_maker", maker)
    return sent


def _h(t):
    return {"Authorization": f"Bearer {t}"}


async def _link(client, h, code):
    from urllib.parse import unquote
    st = (await client.get("/api/discord", headers=h)).json()["invite_url"].split("state=")[1].split("&")[0]
    assert (await client.post("/api/discord/link", json={"code": code, "state": unquote(st)}, headers=h)).status_code == 200


async def test_send_goes_to_the_project_guild_only(client, test_user_token, test_project, db_session, fake):
    h = _h(test_user_token)
    pid = test_project.id
    await _link(client, h, "a")
    await _link(client, h, "b")
    # 1 人が 2 つのサーバーにそれぞれ送り先を持てる
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "みるく", "discord": {"channel_id": "51", "guild_id": G1}}, headers=h)).json()
    lid = t["listener_id"]
    r = await client.put(f"/api/discord/members/{lid}?guild_id={G2}", json={"discord": {"channel_id": "71"}}, headers=h)
    assert r.json() == {"id": lid, "channel_id": "71", "guild_id": G2}
    g1 = {i["id"]: i for i in (await client.get(f"/api/discord/members?guild_id={G1}", headers=h)).json()["items"]}
    g2 = {i["id"]: i for i in (await client.get(f"/api/discord/members?guild_id={G2}", headers=h)).json()["items"]}
    assert g1[lid]["channel_id"] == "51" and g2[lid]["channel_id"] == "71"

    # 選んでいなければどこにも送らない
    assert (await client.get(f"/api/projects/{pid}/discord/guild", headers=h)).json() == {"guild_id": None}
    await bot.send_if_set(pid, t["id"], {"content": "x"})
    assert fake == []
    # 選んだサーバーのチャンネルにだけ送る
    await client.put(f"/api/projects/{pid}/discord/guild", json={"guild_id": G2}, headers=h)
    await bot.send_if_set(pid, t["id"], {"content": "x"})
    await client.put(f"/api/projects/{pid}/discord/guild", json={"guild_id": G1}, headers=h)
    await bot.send_if_set(pid, t["id"], {"content": "x"})
    assert fake == ["71", "51"]
    # 参加者の一覧の目印は、このプロジェクトが送るサーバーでの送り先
    items = (await client.get(f"/api/projects/{pid}/targets", headers=h)).json()["items"]
    assert items[0]["discord_channel_id"] == "51"
    # 一覧で選べる・つないでいないサーバーは選べない
    assert (await client.get("/api/discord/projects", headers=h)).json()["items"] == [{"id": pid, "name": test_project.name, "guild_id": G1}]
    assert (await client.put(f"/api/projects/{pid}/discord/guild", json={"guild_id": "1234"}, headers=h)).status_code == 409

    # 片方のサーバーで外しても、もう片方は残る
    await client.put(f"/api/discord/members/{lid}?guild_id={G1}", json={"discord": None}, headers=h)
    g2 = {i["id"]: i for i in (await client.get(f"/api/discord/members?guild_id={G2}", headers=h)).json()["items"]}
    assert g2[lid]["channel_id"] == "71"
    # サーバーを外すと、そのサーバーに送っていたプロジェクトは送らない状態に戻る
    await client.put(f"/api/projects/{pid}/discord/guild", json={"guild_id": G2}, headers=h)
    assert (await client.delete(f"/api/discord/guilds/{G2}", headers=h)).status_code == 204
    assert (await client.get(f"/api/projects/{pid}/discord/guild", headers=h)).json() == {"guild_id": None}


async def test_other_owner_cannot_choose(client, test_user_token, test_other_user_token, test_project, fake):
    await _link(client, _h(test_user_token), "a")
    o = _h(test_other_user_token)
    assert (await client.put(f"/api/projects/{test_project.id}/discord/guild", json={"guild_id": G1}, headers=o)).status_code == 403
    assert (await client.get("/api/discord/projects", headers=o)).json()["items"] == []


async def test_merge_keeps_channels_per_guild(client, test_user_token, db_session, fake):
    """まとめるとき: keep に無いサーバーの送り先だけ引き継ぐ。"""
    h = _h(test_user_token)
    await _link(client, h, "a")
    await _link(client, h, "b")
    a = (await client.post("/api/listeners", json={"name": "あ", "discord": {"channel_id": "51", "guild_id": G1}}, headers=h)).json()
    b = (await client.post("/api/listeners", json={"name": "い", "discord": {"channel_id": "71", "guild_id": G2}}, headers=h)).json()
    from app.models.listener import Listener
    from app.services.discord_guilds import channels_of
    from app.services.listeners import merge_listeners
    await merge_listeners(db_session, await db_session.get(Listener, a["id"]), await db_session.get(Listener, b["id"]))
    await db_session.commit()
    m = await channels_of(db_session, [a["id"], b["id"]])
    assert {g: c.channel_id for g, c in m[a["id"]].items()} == {G1: "51", G2: "71"} and b["id"] not in m
