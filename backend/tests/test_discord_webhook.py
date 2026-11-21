"""リスナーの Discord 個人チャンネルへ結果を送る（P1）。"""
import pytest

from app.services import discord

GOOD = "https://discord.com/api/webhooks/123456789/abcDEF-token_x"


@pytest.mark.parametrize("url,ok", [
    (GOOD, True),
    ("https://discordapp.com/api/webhooks/1/t", True),
    ("http://discord.com/api/webhooks/1/t", False),
    ("https://evil.example.com/api/webhooks/1/t", False),
    ("https://discord.com.evil.io/api/webhooks/1/t", False),
    ("https://discord.com/api/channels/1/messages", False),
    ("https://discord.com/api/webhooks/1/t?wait=true", False),
    ("https://user:pw@discord.com/api/webhooks/1/t", False),
    ("http://127.0.0.1:8000/api/webhooks/1/t", False),
])
def test_validate(url, ok):
    assert (discord.validate_webhook_url(url) is None) is ok


def test_message_orders_by_rarity_and_counts_lose():
    m = discord.roll_message({
        "target_name": "みるく", "gacha_set_name": "デジタル", "pt_spent": 3000,
        "results": [
            {"prize_name": "スタンプ", "is_lose": False, "tag": {"name": "N", "sort_order": 0}},
            {"prize_name": "ボイス", "is_lose": False, "is_pity": True, "tag": {"name": "SSR", "sort_order": 3}},
            {"prize_name": "スタンプ", "is_lose": False, "tag": {"name": "N", "sort_order": 0}},
            {"prize_name": "ハズレ", "is_lose": True},
        ],
    }, "https://g.example/dl/abc")
    d = m["embeds"][0]["description"]
    assert d.index("ボイス") < d.index("スタンプ") and "スタンプ ×2" in d and "（天井）" in d and "ハズレ ×1" in d
    assert m["embeds"][0]["title"] == "デジタル 4連（3,000pt）"
    assert m["embeds"][0]["url"] == "https://g.example/dl/abc"
    assert m["allowed_mentions"] == {"parse": []}


async def _set(client, token, pid, tid, url):
    return await client.put(f"/api/projects/{pid}/targets/{tid}/discord", json={"webhook_url": url}, headers={"Authorization": f"Bearer {token}"})


async def test_set_get_delete_and_owner_only(client, test_user_token, test_other_user_token, test_project, test_target):
    h = {"Authorization": f"Bearer {test_user_token}"}
    base = f"/api/projects/{test_project.id}/targets/{test_target.id}/discord"
    assert (await client.get(base, headers=h)).json() == {"set": False, "hint": None}
    assert (await _set(client, test_user_token, test_project.id, test_target.id, "https://evil.example.com/api/webhooks/1/t")).status_code == 422
    r = await _set(client, test_user_token, test_project.id, test_target.id, GOOD)
    assert r.status_code == 200 and r.json() == {"set": True, "hint": "…/webhooks/123456789"}
    assert "abcDEF" not in (await client.get(base, headers=h)).text
    assert (await _set(client, test_other_user_token, test_project.id, test_target.id, GOOD)).status_code == 403
    assert (await client.delete(base, headers=h)).status_code == 204
    assert (await client.get(base, headers=h)).json()["set"] is False


async def test_roll_sends_to_webhook(client, test_user_token, test_project, test_target, monkeypatch):
    sent = []

    async def fake(url, payload):
        sent.append((url, payload))
        return True

    monkeypatch.setattr(discord, "send", fake)
    h = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    f = (await client.post(f"/api/projects/{pid}/files/text", json={"label": "壁紙", "content": "x"}, headers=h)).json()
    sid = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "テスト", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()["id"]
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/prizes", json={"name": "壁紙", "weight": 1, "file_id": f["id"]}, headers=h)
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/activate", headers=h)
    # 送り先が無ければ送らない
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": test_target.id, "count": 1}, headers=h)).status_code == 200
    assert sent == []
    await _set(client, test_user_token, pid, test_target.id, GOOD)
    assert (await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": test_target.id, "count": 2}, headers=h)).status_code == 200
    assert len(sent) == 1 and sent[0][0] == GOOD
    emb = sent[0][1]["embeds"][0]
    assert emb["title"].startswith("テスト 2連") and "壁紙 ×2" in emb["description"] and f"/dl/{test_target.dl_token}" in emb["url"]
    # 試し引きは送らない
    await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/test-roll", json={"target_id": test_target.id, "count": 1}, headers=h)
    assert len(sent) == 1
