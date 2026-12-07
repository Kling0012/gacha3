"""Discord に送る結果の本文と受け取りリンク（Bot が使う、#115）。Webhook（#105）は 2026-11-21 に外した。"""

from typing import Optional

from app.config import settings


def new_wins(result: dict) -> list:
    """この引きの前に持っていなかった当たり（#385）。owned_prize_ids は抽選が書く前に数えた所持（取り消し以外の記録と取り込みの開始値）。
    同じガチャの抽選は roll_gacha の排他で順番になるので、同時に引いても二重には載らない。"""
    owned = result["owned_prize_ids"]
    return [r for r in result["results"] if not r["is_lose"] and r["prize_id"] not in owned]


def roll_message(result: dict, dl_url: Optional[str], *, listed: Optional[list] = None) -> dict:
    """Discord に送る本文。当たりを等級の上から、ハズレは数だけ。listed は一覧に載せる結果（None = 全部）。題の連数・pt は引き全体。"""
    wins: dict = {}
    lose = 0
    for r in (result.get("results") or []) if listed is None else listed:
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


def full_dl_url(dl_token: str) -> str:
    return full_url(f"/dl/{dl_token}")


def full_url(path: Optional[str]) -> Optional[str]:
    """サイトの中の道（/s/{code} など）を、Discord に貼れる完全な URL に。"""
    return f"{settings.FRONTEND_URL.rstrip('/')}{path}" if path else None
