"""リスナーの Discord 個人チャンネルへ、引いた結果と受け取りリンクを送る（Webhook）。"""

import logging
from typing import Optional
from urllib.parse import urlsplit

import httpx

from app.config import settings

log = logging.getLogger(__name__)


def validate_webhook_url(url: str) -> Optional[str]:
    """正しければ None、だめなら理由。Discord の host の /api/webhooks/{id}/{token} だけ。"""
    u = urlsplit(url.strip())
    hosts = {h.strip().lower() for h in settings.DISCORD_WEBHOOK_HOSTS.split(",") if h.strip()}
    if u.scheme != "https" and not (settings.DISCORD_WEBHOOK_ALLOW_HTTP and u.scheme == "http"):
        return "https の URL を入れてください"
    if (u.hostname or "").lower() not in hosts:
        return "Discord の Webhook URL を入れてください（https://discord.com/api/webhooks/…）"
    parts = [p for p in u.path.split("/") if p]
    if len(parts) < 4 or parts[0] != "api" or parts[1] != "webhooks" or not parts[2].isdigit():
        return "Discord の Webhook URL を入れてください（https://discord.com/api/webhooks/…）"
    if u.query or u.fragment or u.username or u.password:
        return "Webhook URL に余計な物が付いています"
    return None


def webhook_hint(url: Optional[str]) -> Optional[str]:
    """画面に出す目印（秘密の部分は出さない）。"""
    if not url:
        return None
    parts = [p for p in urlsplit(url).path.split("/") if p]
    return f"…/webhooks/{parts[2]}" if len(parts) >= 3 else "設定済み"


def roll_message(result: dict, dl_url: Optional[str]) -> dict:
    """Discord に送る本文。当たりを等級の上から、ハズレは数だけ。"""
    wins: dict = {}
    lose = 0
    for r in result.get("results") or []:
        if r.get("is_lose"):
            lose += 1
            continue
        tag = r.get("tag") or {}
        key = (r.get("prize_name") or "好きな物と交換", tag.get("name"))
        cur = wins.setdefault(key, {"n": 0, "pity": False, "order": tag.get("sort_order", -1) if tag else -1})
        cur["n"] += 1
        cur["pity"] = cur["pity"] or bool(r.get("is_pity"))
    lines = []
    for (name, tag), v in sorted(wins.items(), key=lambda kv: -kv[1]["order"]):
        lines.append(f"{'**' + tag + '** ' if tag else ''}{name}{' ×' + str(v['n']) if v['n'] > 1 else ''}{'（天井）' if v['pity'] else ''}")
    if lose:
        lines.append(f"ハズレ ×{lose}")
    n = len(result.get("results") or [])
    pt = result.get("pt_spent") or 0
    title = f"{result.get('gacha_set_name', 'ガチャ')} {n}連" + (f"（{pt:,}pt）" if pt else "")
    desc = "\n".join(lines)[:3800] or "（結果なし）"
    if dl_url:
        desc += f"\n\n[受け取りページを開く]({dl_url})"
    embed = {"title": title[:250], "description": desc, "color": 0xE11D48}
    if dl_url:
        embed["url"] = dl_url
    return {
        "content": f"{result.get('target_name', '')} さんのガチャの結果"[:1900],
        "embeds": [embed],
        "allowed_mentions": {"parse": []},
        "username": "ガチャボックス",
    }


async def send(url: str, payload: dict) -> bool:
    """送れたら True。失敗しても抽選は止めない（記録だけ）。リダイレクトは追わない。"""
    if validate_webhook_url(url):
        return False
    try:
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=False) as c:
            r = await c.post(url, json=payload)
        if r.status_code >= 300:
            log.warning("discord webhook %s", r.status_code)
            return False
        return True
    except httpx.HTTPError as e:
        log.warning("discord webhook error %s", type(e).__name__)
        return False


def full_dl_url(dl_token: str) -> str:
    return f"{settings.FRONTEND_URL.rstrip('/')}/dl/{dl_token}"
