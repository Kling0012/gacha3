"""Discord の Bot の設定をサイト管理から入れる（2026-11-22 利用者「トークンはサイト管理から入れられるように」）。

- super_admin だけが入れられる。応答・DB に値（平文）を出さない。
- 画面から入れた値があればそれ、無ければ環境変数（本番は環境変数のままで動きが変わらない）。
"""
import pytest
from sqlalchemy import select

from app.config import settings
from app.models.site_secret import SiteSecret
from app.services import discord_bot as bot
from app.services import site_secrets

TOKEN = "tok-" + "x" * 40
SECRET = "sec-" + "y" * 20


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    for k in ("DISCORD_BOT_TOKEN", "DISCORD_CLIENT_ID", "DISCORD_CLIENT_SECRET"):
        monkeypatch.setattr(settings, k, "")
    site_secrets._cache.clear()
    yield
    site_secrets._cache.clear()


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


async def test_only_super_admin(client, test_user_token):
    assert (await client.get("/api/auth/admin/discord", headers=_h(test_user_token))).status_code == 403
    assert (await client.put("/api/auth/admin/discord", json={"discord_bot_token": TOKEN}, headers=_h(test_user_token))).status_code == 403
    assert site_secrets.get("discord_bot_token") == ""


async def test_save_returns_status_only_and_encrypts(client, super_admin_token, test_user_token, db_session):
    h = _h(super_admin_token)
    r = (await client.get("/api/auth/admin/discord", headers=h)).json()
    assert {k: r[k] for k in site_secrets.KEYS} == {k: {"configured": False, "saved": False} for k in site_secrets.KEYS}
    assert "gateway" in r
    assert (await client.get("/api/discord", headers=_h(test_user_token))).json()["enabled"] is False

    r = await client.put("/api/auth/admin/discord", json={"discord_bot_token": TOKEN, "discord_client_id": "123", "discord_client_secret": SECRET}, headers=h)
    assert r.status_code == 200
    assert TOKEN not in r.text and SECRET not in r.text and "123" not in r.text
    assert {k: r.json()[k] for k in site_secrets.KEYS} == {k: {"configured": True, "saved": True} for k in site_secrets.KEYS}
    rows = (await db_session.execute(select(SiteSecret))).scalars().all()
    assert {x.key for x in rows} == set(site_secrets.KEYS)
    assert all(TOKEN not in x.value_enc and SECRET not in x.value_enc for x in rows)
    # 使う値は画面から入れた値。配信者の画面は Bot ありに変わる
    assert bot.enabled() and site_secrets.get("discord_bot_token") == TOKEN
    st = (await client.get("/api/discord", headers=_h(test_user_token)))
    assert st.json()["enabled"] is True and TOKEN not in st.text and SECRET not in st.text
    # 空の値は入れ替えない（そのまま）
    await client.put("/api/auth/admin/discord", json={"discord_bot_token": "  "}, headers=h)
    assert site_secrets.get("discord_bot_token") == TOKEN


async def test_env_fallback_and_clear(client, super_admin_token, monkeypatch, db_session):
    h = _h(super_admin_token)
    monkeypatch.setattr(settings, "DISCORD_BOT_TOKEN", "env-token")
    r = (await client.get("/api/auth/admin/discord", headers=h)).json()
    assert r["discord_bot_token"] == {"configured": True, "saved": False}
    assert site_secrets.get("discord_bot_token") == "env-token"
    await client.put("/api/auth/admin/discord", json={"discord_bot_token": TOKEN}, headers=h)
    assert site_secrets.get("discord_bot_token") == TOKEN
    r = (await client.put("/api/auth/admin/discord", json={"clear": ["discord_bot_token"]}, headers=h)).json()
    assert r["discord_bot_token"] == {"configured": True, "saved": False}
    assert site_secrets.get("discord_bot_token") == "env-token"
    assert (await db_session.execute(select(SiteSecret))).scalars().all() == []
    assert (await client.put("/api/auth/admin/discord", json={"clear": ["SECRET_KEY"]}, headers=h)).status_code == 422


async def test_undecryptable_value_falls_back_to_env(db_session, monkeypatch):
    monkeypatch.setattr(settings, "DISCORD_BOT_TOKEN", "env-token")
    db_session.add(SiteSecret(key="discord_bot_token", value_enc="not-a-fernet-token"))
    await db_session.commit()
    await site_secrets.load(db_session)
    assert site_secrets.get("discord_bot_token") == "env-token"
