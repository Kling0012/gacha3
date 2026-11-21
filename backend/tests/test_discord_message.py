"""Discord に送る本文（Bot が使う）と、Webhook の口が無いこと（2026-11-21 に外した）。"""
from app.services import discord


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


async def test_webhook_routes_are_gone(client, test_user_token, test_project, test_target):
    h = {"Authorization": f"Bearer {test_user_token}"}
    base = f"/api/projects/{test_project.id}/targets/{test_target.id}/discord"
    for m, u, body in [("GET", base, None), ("PUT", base, {"webhook_url": "https://discord.com/api/webhooks/1/x"}), ("DELETE", base, None), ("POST", base + "/test", None)]:
        r = await client.request(m, u, json=body, headers=h)
        assert r.status_code in (404, 405), (m, r.status_code)
    assert not hasattr(test_target, "discord_webhook_url")
