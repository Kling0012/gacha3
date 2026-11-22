"""受け取りリンクの短い別名（/s/{code}）。

dl_token（64 文字）はそのまま。人に渡すときだけ短い別名を出し、開くと長いリンクへ飛ばす。
英数字 10 文字（62^10 ≒ 8.4×10^17 通り）。総当たりは /s/ の失敗の回数制限で止める。
"""
import re
import secrets
import string

ALPHABET = string.ascii_letters + string.digits
LENGTH = 10
PATTERN = re.compile(rf"^[A-Za-z0-9]{{{LENGTH}}}$")


def new_short_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))


def share_path(code: str | None) -> str | None:
    return f"/s/{code}" if code else None
