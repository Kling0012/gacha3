"""Discord の Bot（#113〜#116）。Discord の API は差し替える。"""
import pytest


from app.models.listener import Listener  # noqa: E402


async def _owner(db, project):
    from app.models.user import User
    return await db.get(User, project.created_by)

from app.config import settings
from app.services import discord, discord_bot as bot

GUILD = "9001"
CHANNELS = [
    {"id": "50", "type": 4, "name": "個人", "position": 0},
    {"id": "51", "type": 0, "name": "みるく", "parent_id": "50", "position": 1},
    {"id": "52", "type": 0, "name": "あお-専用", "parent_id": "50", "position": 2},
    {"id": "53", "type": 0, "name": "雑談", "position": 0},
    {"id": "54", "type": 2, "name": "ボイス", "position": 0},
]


@pytest.fixture
def fake(monkeypatch):
    monkeypatch.setattr(settings, "DISCORD_BOT_TOKEN", "t-test")
    monkeypatch.setattr(settings, "DISCORD_CLIENT_ID", "123")
    monkeypatch.setattr(settings, "DISCORD_CLIENT_SECRET", "s-test")
    calls = []
    state = {"perms": 2048 | 1024}

    async def req(method, path, *, json_body=None, form=None, bot=True):
        calls.append((method, path, json_body, form))
        if path == "/oauth2/token":
            return (200, {"guild": {"id": GUILD, "name": "特典サーバー"}}) if form["code"] == "good" else (400, {})
        if path == f"/guilds/{GUILD}/channels" and method == "GET":
            return 200, CHANNELS
        if path == f"/guilds/{GUILD}/channels" and method == "POST":
            return 201, {"id": "60", "name": json_body["name"], "type": 0}
        if path == "/users/@me":
            return 200, {"id": "777"}
        if path == f"/guilds/{GUILD}/members/777":
            return 200, {"roles": ["5"]}
        if path == f"/guilds/{GUILD}/roles":
            return 200, [{"id": GUILD, "permissions": "0"}, {"id": "5", "permissions": str(state["perms"])}]
        if path.startswith("/channels/") and path.endswith("/messages"):
            return (403, {}) if path.split("/")[2] == "53" else (200, {"id": "1"})
        return 404, None

    monkeypatch.setattr(bot, "_request", req)
    return calls, state




@pytest.fixture
def bg_session(db_session, monkeypatch):
    """回した後の送信（BackgroundTasks）が試験の DB を使うように。"""
    import app.database as database
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def maker():
        yield db_session
    monkeypatch.setattr(database, "async_session_maker", maker)


def test_state_signed_and_expires():
    s = bot.make_state(3, 7)
    assert bot.read_state(s)["p"] == 3
    assert bot.read_state(s[:-1] + ("0" if s[-1] != "0" else "1")) is None
    assert bot.read_state(bot.make_state(3, 7, ttl=-1)) is None


def test_channel_name():
    assert bot.channel_name("Mi Ru  Ku！") == "mi-ru-ku"
    assert bot.channel_name("あお 専用") == "あお-専用"
    assert bot.channel_name("x" * 150) == "x" * 100


async def test_disabled_without_settings(client, test_user_token, test_project, monkeypatch):
    monkeypatch.setattr(settings, "DISCORD_BOT_TOKEN", "")
    h = {"Authorization": f"Bearer {test_user_token}"}
    r = (await client.get(f"/api/projects/{test_project.id}/discord", headers=h)).json()
    assert {k: r[k] for k in ("enabled", "guild", "invite_url", "can_create")} == {"enabled": False, "guild": None, "invite_url": None, "can_create": False}
    # 付けないなら今までどおり作れる
    t = (await client.post(f"/api/projects/{test_project.id}/targets", json={"name": "ふつう"}, headers=h)).json()
    assert t["discord_channel_id"] is None
    r = await client.post(f"/api/projects/{test_project.id}/targets", json={"name": "ぼっと", "discord": {"create": True}}, headers=h)
    assert r.status_code == 503


async def _link(client, h, pid):
    from urllib.parse import unquote
    r = (await client.get(f"/api/projects/{pid}/discord", headers=h)).json()
    st = unquote(r["invite_url"].split("state=")[1])
    return st, r


async def test_invite_link_and_categories(client, test_user_token, test_other_user_token, test_project, fake):
    calls, state = fake
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    st, r = await _link(client, h, pid)
    assert r["enabled"] and r["guild"] is None and r["can_create"] is False
    assert f"permissions={52224 | 16 | 268435456}&" in r["invite_url"] and "t-test" not in r["invite_url"] and "s-test" not in r["invite_url"]
    # 他人の state・悪い code は結べない
    assert (await client.post("/api/discord/link", json={"code": "good", "state": st}, headers={"Authorization": f"Bearer {test_other_user_token}"})).status_code == 400
    assert (await client.post("/api/discord/link", json={"code": "bad", "state": st}, headers=h)).status_code == 502
    r = (await client.post("/api/discord/link", json={"code": "good", "state": st}, headers=h)).json()
    assert r == {"project_id": pid, "guild": {"id": GUILD, "name": "特典サーバー"}}
    c = (await client.get(f"/api/projects/{pid}/discord/channels", headers=h)).json()
    assert [x["id"] for x in c["channels"]] == ["53", "51", "52"]  # テキストだけ
    assert c["missing_permissions"] == ["埋め込みリンク", "ファイルを添付", "チャンネルの管理", "権限の管理"]
    assert c["categories"] == [{"id": "50", "name": "個人", "count": 2}] and c["category_ids"] == [] and c["categories_full"] is False
    assert "targets" not in c  # 設定ページに対応表は置かない
    # カテゴリ: このサーバーのカテゴリだけ。招待は最初から作成の権限つき、選ぶと「新しく作る」が出せる
    assert (await client.put(f"/api/projects/{pid}/discord/settings", json={"category_ids": ["51"]}, headers=h)).status_code == 422
    assert (await client.put(f"/api/projects/{pid}/discord/settings", json={"category_ids": ["50"]}, headers=h)).json()["category_ids"] == ["50"]
    r = (await client.get(f"/api/projects/{pid}/discord", headers=h)).json()
    assert f"permissions={52224 | 16 | 268435456}&" in r["invite_url"] and r["can_create"] is True
    assert "チャンネルの管理" in (await client.get(f"/api/projects/{pid}/discord/channels", headers=h)).json()["missing_permissions"]
    # 他人は見られない
    assert (await client.get(f"/api/projects/{pid}/discord", headers={"Authorization": f"Bearer {test_other_user_token}"})).status_code == 403
    # 外すと結び付けもカテゴリも消える
    assert (await client.delete(f"/api/projects/{pid}/discord", headers=h)).status_code == 204
    r = (await client.get(f"/api/projects/{pid}/discord", headers=h)).json()
    assert r["guild"] is None and r["can_create"] is False


async def test_create_target_with_discord(client, test_user_token, test_project, db_session, fake):
    calls, state = fake
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    url = f"/api/projects/{pid}/targets"
    # 招待前は付けられない
    assert (await client.post(url, json={"name": "a", "discord": {"channel_id": "51"}}, headers=h)).status_code == 409
    (await _owner(db_session, test_project)).discord_guild_id = GUILD
    test_project.discord_send_guild_id = GUILD  # 移行後と同じ: そのサーバーに送るプロジェクト（2026-11-23 案 A）
    await db_session.commit()
    # どちらか片方だけ
    assert (await client.post(url, json={"name": "a", "discord": {}}, headers=h)).status_code == 422
    assert (await client.post(url, json={"name": "a", "discord": {"channel_id": "51", "create": True}}, headers=h)).status_code == 422
    # 既存から選ぶ: テキストチャンネルだけ
    assert (await client.post(url, json={"name": "a", "discord": {"channel_id": "54"}}, headers=h)).status_code == 422
    t = (await client.post(url, json={"name": "みるく", "discord": {"channel_id": "51"}}, headers=h)).json()
    assert t["discord_channel_id"] == "51"
    # 付けない（今までどおり）
    assert (await client.post(url, json={"name": "なし"}, headers=h)).json()["discord_channel_id"] is None
    # 新しく作る: カテゴリ未選択なら作らず、リスナーも作らない
    r = await client.post(url, json={"name": "こはる", "discord": {"create": True}}, headers=h)
    assert r.status_code == 409 and "カテゴリ" in r.json()["detail"]
    (await _owner(db_session, test_project)).discord_category_ids = ["50"]
    await db_session.commit()
    before = len([c for c in calls if c[0] == "POST" and c[1].endswith("/channels")])
    # 名前が重複なら Discord を触らない
    assert (await client.post(url, json={"name": "みるく", "discord": {"create": True}}, headers=h)).status_code == 400
    assert len([c for c in calls if c[0] == "POST" and c[1].endswith("/channels")]) == before
    t = (await client.post(url, json={"name": "こはる Ch", "discord": {"create": True}}, headers=h)).json()
    assert t["discord_channel_id"] == "60" and t["name"] == "こはる Ch"
    m, path, body, _ = [c for c in calls if c[0] == "POST" and c[1].endswith("/channels")][-1]
    assert body["name"] == "こはる-ch" and body["parent_id"] == "50" and body["type"] == 0
    assert {"id": GUILD, "type": 0, "allow": "0", "deny": "1024"} in body["permission_overwrites"]
    assert any(o["id"] == "777" and o["type"] == 1 for o in body["permission_overwrites"])
    # 一覧にも出る
    ts = (await client.get(url, headers=h)).json()
    assert {x["name"]: x.get("discord_channel_id") for x in ts.get("items", ts)}.get("こはる Ch", "60") == "60"


async def test_create_full_categories(client, test_user_token, test_project, db_session, fake, monkeypatch):
    calls, state = fake
    full = [{"id": "50", "type": 4, "name": "個人"}] + [{"id": str(1000 + i), "type": 0, "name": f"c{i}", "parent_id": "50"} for i in range(50)]
    orig = bot._request

    async def req(method, path, **kw):
        if path == f"/guilds/{GUILD}/channels" and method == "GET":
            return 200, full
        return await orig(method, path, **kw)
    monkeypatch.setattr(bot, "_request", req)
    (await _owner(db_session, test_project)).discord_guild_id = GUILD
    test_project.discord_send_guild_id = GUILD  # 移行後と同じ: そのサーバーに送るプロジェクト（2026-11-23 案 A）
    (await _owner(db_session, test_project)).discord_category_ids = ["50"]
    await db_session.commit()
    h = {"Authorization": f"Bearer {test_user_token}"}
    r = await client.post(f"/api/projects/{test_project.id}/targets", json={"name": "いっぱい", "discord": {"create": True}}, headers=h)
    assert r.status_code == 409 and r.json()["detail"] == bot.FULL_MESSAGE
    assert (await client.get(f"/api/projects/{test_project.id}/discord/channels", headers=h)).json()["categories_full"] is True
    names = [x["name"] for x in (await client.get(f"/api/projects/{test_project.id}/targets", headers=h)).json().get("items", [])]
    assert "いっぱい" not in names


async def _setup_roll(client, h, pid):
    f = (await client.post(f"/api/projects/{pid}/files/text", json={"label": "壁紙", "content": "x"}, headers=h)).json()
    sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "テスト", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()["id"]
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "壁紙", "weight": 1, "file_id": f["id"]}, headers=h)
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/activate", headers=h)
    return sid


async def test_roll_sends_to_linked_only(client, test_user_token, test_project, db_session, fake, bg_session):
    calls, state = fake
    from app.models.target import Target
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    (await _owner(db_session, test_project)).discord_guild_id = GUILD
    test_project.discord_send_guild_id = GUILD  # 移行後と同じ: そのサーバーに送るプロジェクト（2026-11-23 案 A）
    await db_session.commit()
    url = f"/api/projects/{pid}/targets"
    linked = (await client.post(url, json={"name": "みるく", "discord": {"channel_id": "51"}}, headers=h)).json()
    plain = (await client.post(url, json={"name": "なし"}, headers=h)).json()
    broken = (await client.post(url, json={"name": "雑談の人", "discord": {"channel_id": "53"}}, headers=h)).json()
    sid = await _setup_roll(client, h, pid)
    posts = lambda: [c for c in calls if c[1].endswith("/messages")]  # noqa: E731
    base = f"/api/projects/{pid}/gacha-sets/{sid}"
    await client.post(f"{base}/test-roll", json={"target_id": linked["id"], "count": 1}, headers=h)
    assert posts() == []  # 試し引きは送らない
    await client.post(f"{base}/roll", json={"target_id": plain["id"], "count": 1}, headers=h)
    assert posts() == []  # 付けない人には送らない
    await client.post(f"{base}/roll", json={"target_id": linked["id"], "count": 2}, headers=h)
    (m, path, body, _), = posts()
    assert path == "/channels/51/messages" and body["allowed_mentions"] == {"parse": []}
    assert "壁紙 ×2" in body["embeds"][0]["description"] and "/s/" in str(body)  # 渡すのは短いリンク
    from app.services.discord_guilds import channel_of
    t = await channel_of(db_session, linked["listener_id"], GUILD)  # 送った記録はそのサーバーの送り先に残る（2026-11-23 案 A）
    await db_session.refresh(t)
    assert t.last_sent_at is not None and t.last_error is None
    # 失敗は記録する（抽選は取り消さない）
    r = await client.post(f"{base}/roll", json={"target_id": broken["id"], "count": 1}, headers=h)
    assert r.status_code == 200
    t = await channel_of(db_session, broken["listener_id"], GUILD)
    await db_session.refresh(t)
    assert t.last_error and t.last_sent_at is None
    # 送るサーバーを外したプロジェクトは送らない
    test_project.discord_send_guild_id = None
    await db_session.commit()
    n = len(posts())
    await client.post(f"{base}/roll", json={"target_id": linked["id"], "count": 1}, headers=h)
    assert len(posts()) == n


async def test_link_existing_target(client, test_user_token, test_other_user_token, test_project, db_session, fake):
    calls, state = fake
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "あとから"}, headers=h)).json()
    url = f"/api/projects/{pid}/targets/{t['id']}/discord-channel"
    # 招待前は結べない（外すのはできる）
    assert (await client.put(url, json={"discord": {"channel_id": "51"}}, headers=h)).status_code == 409
    (await _owner(db_session, test_project)).discord_guild_id = GUILD
    test_project.discord_send_guild_id = GUILD  # 移行後と同じ: そのサーバーに送るプロジェクト（2026-11-23 案 A）
    await db_session.commit()
    assert (await client.put(url, json={"discord": {"channel_id": "51"}}, headers={"Authorization": f"Bearer {test_other_user_token}"})).status_code == 403
    assert (await client.put(url, json={"discord": {"channel_id": "54"}}, headers=h)).status_code == 422  # ボイスは不可
    assert (await client.put(url, json={"discord": {"channel_id": "51"}}, headers=h)).json()["discord_channel_id"] == "51"
    # 付け替え
    assert (await client.put(url, json={"discord": {"channel_id": "52"}}, headers=h)).json()["discord_channel_id"] == "52"
    # 外す: チャンネルは消さない（DELETE を Discord に送らない）
    assert (await client.put(url, json={"discord": None}, headers=h)).json()["discord_channel_id"] is None
    assert not any(c[0] == "DELETE" for c in calls)
    # 新しく作る: リスナー名で
    (await _owner(db_session, test_project)).discord_category_ids = ["50"]
    await db_session.commit()
    assert (await client.put(url, json={"discord": {"create": True}}, headers=h)).json()["discord_channel_id"] == "60"
    body = [c for c in calls if c[0] == "POST" and c[1].endswith("/channels")][-1][2]
    assert body["name"] == "あとから" and body["parent_id"] == "50"
    ts = (await client.get(f"/api/projects/{pid}/targets", headers=h)).json()
    items = ts.get("items", ts) if isinstance(ts, dict) else ts
    assert next(x for x in items if x["id"] == t["id"])["discord_channel_id"] == "60"
