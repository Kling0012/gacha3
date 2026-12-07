"""受け取りページの配信者欄（#390）: 公開 API に出す中身と、アイコンの作り直し。"""
import io
from functools import lru_cache
from typing import Optional

from app.models.user import User

ICON_FORMATS = ("PNG", "JPEG", "WEBP", "GIF")
ICON_MAX_BYTES = 10 * 1024 * 1024
ICON_MAX_PIXELS = 40_000_000  # 展開でメモリを使い切らない上限
ICON_SIDE = 256


@lru_cache(maxsize=128)  # 上げたファイルの中身は変わらないので、開かれるたびに作り直さない（1 枚は数十 KB まで）
def render_icon(path: str) -> bytes:
    """画像を 256px までの WebP に作り直す（元のファイルは公開しない。EXIF などは持ち出さない）。
    画像でない・開けない・大きすぎる物は ValueError。"""
    from PIL import Image, ImageOps
    try:
        with Image.open(path, formats=ICON_FORMATS) as src:
            if src.width * src.height > ICON_MAX_PIXELS:
                raise ValueError("画素数が大きすぎます")
            im = ImageOps.exif_transpose(src).convert("RGBA")
    except (OSError, SyntaxError, Image.DecompressionBombError) as e:
        raise ValueError("画像を読み込めませんでした") from e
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
