"""
受け取りトークン（dl_token）の形の確認。

dl_token は `secrets.token_urlsafe(48)` で作るので、使う文字は
`[A-Za-z0-9_-]` だけで、長さは 64 文字まで（`Target.dl_token` は String(64)）。

それ以外の文字 — とくに NUL 文字（%00）— をそのまま DB に渡すと、
SQLite では 404 になるのに PostgreSQL（asyncpg）は
CharacterNotInRepertoireError を出して 500 になる（#519）。
"""
import re

# Target.dl_token の String(64) に合わせる
DL_TOKEN_MAX_LENGTH = 64
_DL_TOKEN_RE = re.compile(r"\A[A-Za-z0-9_-]{1,%d}\Z" % DL_TOKEN_MAX_LENGTH)


def is_lookupable_dl_token(token) -> bool:
    """DB に問い合わせてよい形のトークンか。違えば問い合わせずに 404 にする。"""
    return isinstance(token, str) and _DL_TOKEN_RE.match(token) is not None
