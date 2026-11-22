"""Discord の Bot を配信者の口（/api/discord…）で（2026-11-22）。古い /projects/{pid}/discord… も同じ値を返す。"""
from urllib.parse import unquote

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
