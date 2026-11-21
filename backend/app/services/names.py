"""リスナー名の比べ方（2026-11-21 利用者決定）。保存する名前は打ったまま、比べるときだけ揃える。

NFKC（全角半角をそろえる）→ 空白を全部除く → 小文字。フロントの domain/names.ts の nameKey と同じ。
"""
import re
import unicodedata


def name_key(name: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", name or "")).lower()
