"""Discord の文面（#384）。Discord の API は差し替える。"""
import json
import pathlib

import pytest

from app.services import discord
from tests.test_discord_bot import GUILD, _owner, _setup_roll, bg_session, fake  # noqa: F401

TABLE = json.loads((pathlib.Path(__file__).resolve().parents[2] / "frontend/tests/fixtures/discordMessage.json").read_text())
DL = "https://example.com/dl/abc"


def result(name="みるく", gacha="夏のガチャ", n=1, pt=0):
    return {"target_name": name, "gacha_set_name": gacha, "pt_spent": pt,
            "results": [{"prize_id": 1, "prize_name": "壁紙", "is_lose": False} for _ in range(n)]}


@pytest.mark.parametrize("case", TABLE["cases"], ids=lambda c: c["name"])
def test_fill_matches_shared_table(case):
    assert discord.fill(case["template"], TABLE["values"], TABLE["default"]) == case["want"]


def test_message_fills_first_line_and_keeps_embed():
    r = result(n=2, pt=3000)
    plain = discord.roll_message(r, DL)
    m = discord.roll_message(r, DL, template="#リスナー名#|#ガチャ名#|#連数#|#pt#|#景品#|#受け取りリンク#")
    assert m["content"] == f"みるく|夏のガチャ|2|3,000|壁紙 ×2|{DL}"
    assert m["embeds"] == plain["embeds"] and m["allowed_mentions"] == {"parse": []}


def test_link_is_empty_without_url():
    assert discord.roll_message(result(), None, template="受け取り:#受け取りリンク#")["content"] == "受け取り:"
    # 置き換えた後が空なら今の文面
    assert discord.roll_message(result(), None, template="#受け取りリンク#")["content"] == "みるく さんのガチャの結果"


def test_values_are_not_expanded_again():
    assert discord.roll_message(result(name="#ガチャ名#"), None, template="#リスナー名#")["content"] == "#ガチャ名#"


def test_long_listener_name_is_cut_at_1900():
    assert discord.roll_message(result(name="あ" * 5000), None, template="#リスナー名#")["content"] == "あ" * 1900
    assert len(discord.roll_message(result(name="あ" * 5000), None)["content"]) == 1900


@pytest.mark.parametrize("emoji", ["\U0001F600", "\U0001F468‍\U0001F469‍\U0001F467", "\U0001F44D\U0001F3FD",
                                   "\U0001F1EF\U0001F1F5", "❤️", "1️⃣", "が"])
def test_cut_never_splits_an_emoji(emoji):
    for pad in range(1900 - len(emoji), 1901):
        out = discord.roll_message(result(name="a" * pad + emoji + "z"), None, template="#リスナー名#")["content"]
        assert len(out) <= 1900
        assert out in ("a" * pad, "a" * pad + emoji, "a" * pad + emoji + "z"), (pad, out[1890:])


def test_cut_keeps_flag_pairs():
    jp = "\U0001F1EF\U0001F1F5"
    out = discord.roll_message(result(name="a" + jp * 1000), None, template="#リスナー名#")["content"]
    assert out == "a" + jp * 949


async def test_template_api_default_save_reset_and_limits(client, test_user_token, test_other_user_token, test_project):
    h = {"Authorization": f"Bearer {test_user_token}"}
    url = f"/api/projects/{test_project.id}/discord/message"
    assert (await client.get(url, headers=h)).json() == {"template": None}
    assert (await client.put(url, json={"template": "#リスナー名# さん\n🎉"}, headers=h)).json() == {"template": "#リスナー名# さん\n🎉"}
    assert (await client.put(url, json={"template": "あ" * 1001}, headers=h)).status_code == 422
    assert (await client.put(url, json={"template": "😀" * 1000}, headers=h)).status_code == 200
    assert (await client.put(url, json={}, headers=h)).status_code == 422
    for blank in ("  \n", None):
        assert (await client.put(url, json={"template": blank}, headers=h)).json() == {"template": None}
    other = {"Authorization": f"Bearer {test_other_user_token}"}
    assert (await client.get(url, headers=other)).status_code == 403
    assert (await client.put(url, json={"template": "x"}, headers=other)).status_code == 403


async def test_roll_and_resend_use_the_project_template(client, test_user_token, test_project, db_session, fake, bg_session):  # noqa: F811
    calls, _ = fake
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    (await _owner(db_session, test_project)).discord_guild_id = GUILD
    test_project.discord_send_guild_id = GUILD
    await db_session.commit()
    await client.put(f"/api/projects/{pid}/discord/feed", json={"channel_id": "52", "guild_id": GUILD}, headers=h)
    await client.put(f"/api/projects/{pid}/discord/message", json={"template": "#リスナー名#へ #受け取りリンク#"}, headers=h)
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "みるく", "discord": {"channel_id": "51"}}, headers=h)).json()
    sid = await _setup_roll(client, h, pid)
    r = (await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": t["id"], "count": 1}, headers=h)).json()
    sent = lambda cid: [c[2]["content"] for c in calls if c[1] == f"/channels/{cid}/messages"]  # noqa: E731
    assert sent("51")[-1].startswith("みるくへ http") and "/s/" in sent("51")[-1]
    assert sent("52")[-1] == "みるくへ "  # 結果を流すチャンネルにはリンクを出さない
    assert (await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/resend", headers=h)).status_code == 200
    assert sent("51")[-1] == sent("51")[0] and len(sent("51")) == 2
    # 受け取りリンクを送らない設定なら空
    await client.put("/api/discord/preferences", json={"send_link": False}, headers=h)
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": t["id"], "count": 1}, headers=h)
    assert sent("51")[-1] == "みるくへ "
