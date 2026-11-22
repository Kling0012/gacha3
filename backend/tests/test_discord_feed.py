"""プロジェクトの結果を流すチャンネル（A-2）。Discord の API は差し替える。"""
from app.models.project import Project
from tests.test_discord_bot import GUILD, _owner, _setup_roll, bg_session, fake  # noqa: F401


async def test_feed_choose_and_send(client, test_user_token, test_other_user_token, test_project, db_session, fake, bg_session):  # noqa: F811
    calls, _ = fake
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    (await _owner(db_session, test_project)).discord_guild_id = GUILD
    await db_session.commit()
    url = f"/api/projects/{pid}/discord/feed"
    assert (await client.get(url, headers=h)).json() == {"channel_id": None, "guild_id": None, "last_error": None}  # 既定はなし
    assert (await client.get(url, headers={"Authorization": f"Bearer {test_other_user_token}"})).status_code == 403
    assert (await client.put(url, json={"channel_id": "54"}, headers=h)).status_code == 422  # ボイスは選べない
    assert (await client.put(url, json={"channel_id": "50"}, headers=h)).status_code == 422  # カテゴリも
    sid = await _setup_roll(client, h, pid)
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "みるく"}, headers=h)).json()
    posts = lambda: [c for c in calls if c[1].endswith("/messages")]  # noqa: E731
    base = f"/api/projects/{pid}/gacha-sets/{sid}"
    await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 1}, headers=h)
    assert posts() == []  # 選ぶまでは流さない

    r = await client.put(url, json={"channel_id": "51", "guild_id": GUILD}, headers=h)
    assert r.json() == {"channel_id": "51", "guild_id": GUILD, "last_error": None}
    await client.post(f"{base}/test-roll", json={"target_id": t["id"], "count": 1}, headers=h)
    assert posts() == []  # 試しの引きは流さない
    await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 2}, headers=h)
    (_, path, body, _), = posts()
    assert path == "/channels/51/messages" and "みるく" in body["content"] and "壁紙 ×2" in body["embeds"][0]["description"]
    assert "/s/" not in str(body) and "url" not in body["embeds"][0]  # 受け取りリンクは流さない

    # 送れなくても引きは成功、失敗はプロジェクトに残り、送れたら消える
    await client.put(url, json={"channel_id": "53"}, headers=h)
    assert (await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 1}, headers=h)).status_code == 200
    p = await db_session.get(Project, pid)
    await db_session.refresh(p)
    assert p.discord_feed_last_error
    assert (await client.get(url, headers=h)).json()["last_error"] == p.discord_feed_last_error
    await client.put(url, json={"channel_id": "51"}, headers=h)
    await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 1}, headers=h)
    await db_session.refresh(p)
    assert p.discord_feed_last_error is None

    # なしに戻すと流さない
    n = len(posts())
    assert (await client.put(url, json={"channel_id": None}, headers=h)).json()["channel_id"] is None
    await client.post(f"{base}/roll", json={"target_id": t["id"], "count": 1}, headers=h)
    assert len(posts()) == n


async def test_guild_member_names(client, test_user_token, test_project, db_session, fake, monkeypatch):  # noqa: F811
    from app.services import discord_bot as bot
    calls, _ = fake
    h = {"Authorization": f"Bearer {test_user_token}"}
    url = "/api/discord/guild-members"
    assert (await client.get(url, headers=h)).json() == {"names": [], "error": None}  # つないでいなければ何も聞かない
    assert not any("/members?" in c[1] for c in calls)
    (await _owner(db_session, test_project)).discord_guild_id = GUILD
    await db_session.commit()
    orig = bot._request
    state = {"status": 403}

    async def req(method, path, **kw):
        if path == f"/guilds/{GUILD}/members?limit=1000":
            return (state["status"], [
                {"nick": "みるく姫", "user": {"username": "milk", "global_name": "みるく"}},
                {"user": {"username": "ao", "global_name": "あお"}},
                {"user": {"username": "plain"}},
                {"user": {"username": "gachabot", "bot": True}},
                {"user": {"username": "ao", "global_name": "あお"}},
            ]) if state["status"] == 200 else (state["status"], {"code": 50001})
        return await orig(method, path, **kw)
    monkeypatch.setattr(bot, "_request", req)
    r = (await client.get(url, headers=h)).json()
    assert r["names"] == [] and "Server Members Intent" in r["error"]  # Intent が無いと 403
    state["status"] = 200
    r = (await client.get(url, headers=h)).json()
    assert r == {"names": ["みるく姫", "あお", "plain"], "error": None}  # Bot を除き、同じ名前は 1 つ
