"""受け取りページの配信者欄（#390）: 公開 API に出す中身と、アイコンの作り直し。"""
import io
from functools import lru_cache
from threading import Lock
from typing import Optional

from app.models.user import User

ICON_FORMATS = ("PNG", "JPEG", "WEBP", "GIF")
ICON_MAX_BYTES = 10 * 1024 * 1024
ICON_MAX_PIXELS = 40_000_000  # 展開でメモリを使い切らない上限
ICON_SIDE = 256
NOT_IMAGE = "アイコンには PNG・JPEG・WebP・GIF の画像を選んでください"
TOO_LARGE = "画像の縦横が大きすぎます。小さくしてから選んでください"
_decoding = Lock()  # 展開は 1 枚で数百 MB になり得るので 1 本ずつ（使い回しに当たる時は通らない）


@lru_cache(maxsize=128)  # 上げたファイルの中身は変わらないので、開かれるたびに作り直さない（1 枚は数十 KB まで）
def render_icon(path: str) -> bytes:
    """画像を 256px までの WebP に作り直す（元のファイルは公開しない。EXIF などは持ち出さない）。
    画像でない・開けない・大きすぎる物は、画面に出せる文の ValueError。"""
    from PIL import Image, ImageOps
    with _decoding:
        try:
            with Image.open(path, formats=ICON_FORMATS) as src:
                im = None if src.width * src.height > ICON_MAX_PIXELS else ImageOps.exif_transpose(src).convert("RGBA")
        except Image.DecompressionBombError as e:
            raise ValueError(TOO_LARGE) from e
        except (OSError, SyntaxError, ValueError) as e:
            raise ValueError(NOT_IMAGE) from e
        if im is None:
            raise ValueError(TOO_LARGE)
        im.thumbnail((ICON_SIDE, ICON_SIDE))
        clean = Image.new("RGBA", im.size)
        clean.paste(im)
        buf = io.BytesIO()
        clean.save(buf, "WEBP", quality=86)
        return buf.getvalue()


def public_profile(user: User, dl_token: str) -> Optional[dict]:
    """受け取りページに足す欄。何も設定していなければ None（応答は今まで通り）。"""
    icon = user.profile_icon_file_id
    out = {
        "handle": user.profile_handle,
        "bio": user.profile_bio,
        "icon_url": f"/api/download/{dl_token}/icon?v={icon}" if icon else None,
        "links": user.profile_links or [],
    }
    return out if any(out.values()) else None


def profile_with_next_stream(user: User, dl_token: str, nxt: Optional[dict]) -> Optional[dict]:
    """public_profile に次の配信を足す。ほかの欄が空でも回があれば「次の配信」だけの profile を出す（show_next が ON の時）。"""
    out = public_profile(user, dl_token)
    if out is None and nxt is None:
        return None
    out = out or {"handle": None, "bio": None, "icon_url": None, "links": []}
    if nxt:
        out["next_stream"] = {"title": nxt["title"], "starts_at": nxt["starts_at"].isoformat(),
                              "ends_at": nxt["ends_at"].isoformat()}
    return out
