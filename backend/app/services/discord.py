"""Discord に送る結果の本文と受け取りリンク（Bot が使う、#115）。Webhook（#105）は 2026-11-21 に外した。"""

import re
import unicodedata
from typing import Optional

from app.config import settings

CONTENT_MAX = 1900
_TOKEN = re.compile("#(リスナー名|ガチャ名|連数|pt|景品|受け取りリンク)#")


def _regional(c: str) -> bool:
    return "\U0001F1E6" <= c <= "\U0001F1FF"


def _joined(s: str, i: int) -> bool:
    """s[i-1] と s[i] が 1 つの見た目の文字か（ZWJ の組・結合文字と異体字・肌色・旗）。
    shortcut: 絵文字と結合文字だけを見る。ハングルの字母なども分けない必要が出たら regex の \\X にする。"""
    prev, c = s[i - 1], s[i]
    if "‍" in (prev, c) or unicodedata.category(c).startswith("M"):
        return True
    if "\U0001F3FB" <= c <= "\U0001F3FF" or "\U000E0020" <= c <= "\U000E007F":
        return True
    if not _regional(c):
        return False
    n = 0
    while n < i and _regional(s[i - n - 1]):
        n += 1
    return n % 2 == 1  # 国旗は 2 つで 1 組


def _cut(s: str, limit: int) -> str:
    if len(s) <= limit:
        return s
    while limit and _joined(s, limit):
        limit -= 1
    return s[:limit]


def fill(template: Optional[str], values: dict, default: str) -> str:
    """本文の 1 行目（#384）。知らない #…# は残し、置き換えた後が空白だけなら既定の文面。
    画面の見本（frontend の domain/discordMessage.ts）と同じ置き換え。対応表は frontend/tests/fixtures/discordMessage.json。"""
    text = _cut(_TOKEN.sub(lambda m: values[m[1]], template or ""), CONTENT_MAX)
    return text if text.strip() else _cut(default, CONTENT_MAX)


def new_wins(result: dict) -> list:
    """この引きで初めて持った景品の当たり（#385）。抽選の is_new（ファイル単位。ファイルの無い景品は景品単位）を使う。
    is_new は 1 個目にしか立たないので、同じ景品の 2 個目からも載せる（×N）。"""
    new = {r["prize_id"] for r in result["results"] if r["is_new"]}
    return [r for r in result["results"] if not r["is_lose"] and r["prize_id"] in new]


def roll_message(result: dict, dl_url: Optional[str], *, listed: Optional[list] = None, template: Optional[str] = None) -> dict:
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
    name = result.get("target_name") or ""
    values = {"リスナー名": name, "ガチャ名": result.get("gacha_set_name") or "", "連数": str(n), "pt": f"{pt:,}",
              "景品": "\n".join(lines), "受け取りリンク": dl_url or ""}
    return {
        "content": fill(template, values, f"{name} さんのガチャの結果"),
        "embeds": [embed],
        "allowed_mentions": {"parse": []},
        "username": "ガチャボックス",
    }


def full_dl_url(dl_token: str) -> str:
    return full_url(f"/dl/{dl_token}")


def full_url(path: Optional[str]) -> Optional[str]:
    """サイトの中の道（/s/{code} など）を、Discord に貼れる完全な URL に。"""
    return f"{settings.FRONTEND_URL.rstrip('/')}{path}" if path else None
