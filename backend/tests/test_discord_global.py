"""Discord の Bot を配信者の口（/api/discord…）で（2026-11-22）。古い /projects/{pid}/discord… も同じ値を返す。"""
from urllib.parse import unquote

from app.models.listener import Listener
from app.services import discord_bot as bot
from tests.test_discord_bot import GUILD, fake  # noqa: F401  （Discord の API の差し替え）


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


async def test_global_invite_settings_unlink(client, test_user_token, test_other_user_token, test_project, fake):  # noqa: F811
    h = _h(test_user_token)
    r = (await client.get("/api/discord", headers=h)).json()
    assert r["enabled"] and r["guild"] is None and r["can_create"] is False
    st = unquote(r["invite_url"].split("state=")[1].split("&")[0])
    assert "p" not in bot.read_state(st)  # プロジェクトに縛られない招待
    assert (await client.post("/api/discord/link", json={"code": "good", "state": st}, headers=_h(test_other_user_token))).status_code == 400
    r = (await client.post("/api/discord/link", json={"code": "good", "state": st}, headers=h)).json()
    assert r == {"project_id": None, "guild": {"id": GUILD, "name": "特典サーバー"}}
    c = (await client.get("/api/discord/channels", headers=h)).json()
    assert [x["id"] for x in c["channels"]] == ["53", "51", "52"] and c["categories"][0]["id"] == "50"
    assert (await client.put("/api/discord/settings", json={"category_ids": ["51"]}, headers=h)).status_code == 422
    assert (await client.put("/api/discord/settings", json={"category_ids": ["50"]}, headers=h)).json() == {"category_ids": ["50"]}
    r = (await client.get("/api/discord", headers=h)).json()
    assert r["guild"]["name"] == "特典サーバー" and r["can_create"] is True
    # 古い口も同じ配信者の値
    old = (await client.get(f"/api/projects/{test_project.id}/discord", headers=h)).json()
    assert old["guild"] == r["guild"] and old["can_create"] is True
    assert (await client.get(f"/api/projects/{test_project.id}/discord/channels", headers=h)).json()["category_ids"] == ["50"]
    # 他人の配信者の口は自分の値（未接続）
    assert (await client.get("/api/discord", headers=_h(test_other_user_token))).json()["guild"] is None
    assert (await client.get("/api/discord/channels", headers=_h(test_other_user_token))).status_code == 409
    assert (await client.delete("/api/discord", headers=h)).status_code == 204
    assert (await client.get("/api/discord", headers=h)).json()["guild"] is None
    assert (await client.get(f"/api/projects/{test_project.id}/discord", headers=h)).json()["guild"] is None


async def test_old_project_invite_still_returns_project(client, test_user_token, test_project, fake):  # noqa: F811
    h = _h(test_user_token)
    r = (await client.get(f"/api/projects/{test_project.id}/discord", headers=h)).json()
    st = unquote(r["invite_url"].split("state=")[1].split("&")[0])
    r = (await client.post("/api/discord/link", json={"code": "good", "state": st}, headers=h)).json()
    assert r["project_id"] == test_project.id
    assert (await client.get("/api/discord", headers=h)).json()["guild"]["id"] == GUILD


async def test_listener_channel_from_person(client, test_user_token, test_other_user_token, test_project, db_session, fake):  # noqa: F811
    calls, _ = fake
    h = _h(test_user_token)
    t = (await client.post(f"/api/projects/{test_project.id}/targets", json={"name": "ひと"}, headers=h)).json()
    lid = t["listener_id"]
    url = f"/api/listeners/{lid}/discord-channel"
    assert (await client.put(url, json={"discord": {"channel_id": "51"}}, headers=h)).status_code == 409  # 招待前
    assert (await client.put(url, json={"discord": None}, headers=h)).status_code == 200  # 外すのはできる
    from app.models.user import User
    u = await db_session.get(User, test_project.created_by)
    u.discord_guild_id = GUILD
    await db_session.commit()
    assert (await client.put(url, json={"discord": {"channel_id": "51"}}, headers=_h(test_other_user_token))).status_code == 404
    assert (await client.put(url, json={"discord": {"channel_id": "54"}}, headers=h)).status_code == 422
    assert (await client.put(url, json={"discord": {"channel_id": "51"}}, headers=h)).json() == {"id": lid, "discord_channel_id": "51"}
    assert (await client.put(url, json={"discord": {"channel_id": "52"}}, headers=h)).json()["discord_channel_id"] == "52"
    assert (await client.get(f"/api/listeners/{lid}", headers=h)).json()["discord_channel_id"] == "52"
    assert (await client.put(url, json={"discord": None}, headers=h)).json()["discord_channel_id"] is None
    assert not any(c[0] == "DELETE" for c in calls)  # チャンネルは消さない
    lis = await db_session.get(Listener, lid)
    await db_session.refresh(lis)
    assert lis.discord_channel_id is None
    # 新しく作るはカテゴリを選んでから、人の名前で
    assert (await client.put(url, json={"discord": {"create": True}}, headers=h)).status_code == 409
    u.discord_category_ids = ["50"]
    await db_session.commit()
    assert (await client.put(url, json={"discord": {"create": True}}, headers=h)).json()["discord_channel_id"] == "60"
    body = [c for c in calls if c[0] == "POST" and c[1].endswith("/channels")][-1][2]
    assert body["name"] == "ひと" and body["parent_id"] == "50"
