"""結果のカードの設定と共有ページ（2026-11-24 段 8）。"""
import io
import os
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from PIL import Image
from sqlalchemy import select

from app.config import settings
from app.middleware import rate_limit as rl
from app.models.billing import Entitlement, SharedCard


@pytest.fixture
def billing_on(monkeypatch, tmp_path):
    rl._fallback_store.clear()
    monkeypatch.setattr(rl, "_get_redis", AsyncMock(return_value=None))
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "OAUTH_REDIRECT_BASE", "https://pon.example")
    yield
    rl._fallback_store.clear()


def H(t):
    return {"Authorization": f"Bearer {t}"}


def png():
    b = io.BytesIO(); Image.new("RGB", (120, 63), (10, 20, 30)).save(b, "PNG"); return b.getvalue()


async def _grant(db, user, tier):
    now = datetime.now(timezone.utc)
    db.add(Entitlement(user_id=user.id, tier=tier, source="admin", starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=1)))
    await db.commit()


async def test_off_404(client, test_user_token):
    assert (await client.get("/api/card-design", headers=H(test_user_token))).status_code == 404


async def test_defaults_and_free_limits(client, test_user_token, billing_on):
    d = (await client.get("/api/card-design", headers=H(test_user_token))).json()
    assert (d["template"], d["ratio"], d["dense"], d["watermark_show"], d["tags"]) == ("ribbon", "wide", "A", True, ["ガチャボックス"])
    ok = await client.put("/api/card-design", headers=H(test_user_token), json={"template": "knight", "ratio": "tall", "dense": "D"})
    assert ok.json()["template"] == "knight" and ok.json()["ratio"] == "tall"
    assert (await client.put("/api/card-design", headers=H(test_user_token), json={"watermark_show": False})).status_code == 402
    assert (await client.put("/api/card-design", headers=H(test_user_token), json={"template": "zzz"})).status_code == 422


async def test_500_can_change_watermark_and_tags(client, test_user, test_user_token, db_session, billing_on):
    await _grant(db_session, test_user, 500)
    r = await client.put("/api/card-design", headers=H(test_user_token),
                         json={"watermark_show": False, "watermark_text": "あおいの景品", "tags": ["IRIAM", "知らないタグ"]})
    assert r.json()["watermark_show"] is False and r.json()["watermark_text"] == "あおいの景品" and r.json()["tags"] == ["IRIAM"]


async def test_shared_page_og_and_expiry(client, test_user_token, db_session, billing_on):
    r = await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("c.png", png(), "image/png")}, params={"title": "冬の<景品>"})
    assert r.status_code == 201 and r.json()["url"].startswith("https://pon.example/c/")
    cid = r.json()["id"]
    page = (await client.get(f"/c/{cid}")).text
    assert 'name="twitter:card" content="summary_large_image"' in page
    assert f'property="og:image" content="https://pon.example/api/shared-cards/{cid}/image"' in page
    assert "冬の&lt;景品&gt;" in page and "/dl/" not in page
    assert (await client.get(f"/api/shared-cards/{cid}/image")).headers["content-type"] == "image/png"
    row = (await db_session.execute(select(SharedCard))).scalars().one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    await db_session.commit()
    assert (await client.get(f"/c/{cid}")).status_code == 404
    await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("c.png", png(), "image/png")})
    assert (await db_session.get(SharedCard, cid)) is None  # 次に作った時に消える


async def test_shared_rejects_non_png_and_big(client, test_user_token, billing_on):
    assert (await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("c.png", b"GIF89a....", "image/png")})).status_code == 422
    big = b"\x89PNG\r\n\x1a\n" + b"0" * (2 * 1024 * 1024)
    assert (await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("c.png", big, "image/png")})).status_code == 413


async def test_lapsed_save_keeps_500_values(client, test_user, test_user_token, db_session, billing_on):
    """#408: 500 が切れた人の保存は、伏せて返した既定値で 500 の値を上書きしない。プランが戻ったら前の値を使う。"""
    await _grant(db_session, test_user, 500)
    img = (await client.post("/api/design-images", headers=H(test_user_token), files={"file": ("a.png", png(), "image/png")})).json()["id"]
    saved = {"watermark_show": False, "watermark_text": "あおいの景品", "image_id": img, "tags": ["IRIAM"]}
    assert (await client.put("/api/card-design", headers=H(test_user_token), json=saved)).status_code == 200
    ent = (await db_session.execute(select(Entitlement).where(Entitlement.user_id == test_user.id))).scalars().one()
    ent.ends_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db_session.commit()
    # 画面は GET の答え（切れた間は 500 の値を伏せた物）をそのまま送り返す
    lapsed = (await client.get("/api/card-design", headers=H(test_user_token))).json()
    r = await client.put("/api/card-design", headers=H(test_user_token), json={**lapsed, "template": "knight"})
    assert r.status_code == 200 and r.json()["template"] == "knight" and r.json()["image_id"] is None
    ent.ends_at = datetime.now(timezone.utc) + timedelta(days=1)
    await db_session.commit()
    back = (await client.get("/api/card-design", headers=H(test_user_token))).json()
    assert (back["template"], back["watermark_show"], back["watermark_text"], back["image_id"], back["tags"]) == ("knight", False, "あおいの景品", img, ["IRIAM"])


async def test_shared_rate_limit_per_user(client, test_user_token, test_other_user_token, billing_on, monkeypatch):
    monkeypatch.setattr(settings, "SHARED_CARD_RATE_LIMIT_PER_HOUR", 2)
    for _ in range(2):
        r = await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("c.png", png(), "image/png")})
        assert r.status_code == 201
    limited = await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("c.png", png(), "image/png")})
    assert limited.status_code == 429
    assert limited.headers["retry-after"] == "3600"
    # 別ユーザーは独立してカウントされる
    other = await client.post("/api/shared-cards", headers=H(test_other_user_token), files={"file": ("c.png", png(), "image/png")})
    assert other.status_code == 201


async def test_shared_max_per_user_evicts_oldest_and_ignores_missing_file(
    client, test_user, test_user_token, test_other_user_token, db_session, billing_on, monkeypatch, tmp_path
):
    monkeypatch.setattr(settings, "SHARED_CARD_MAX_PER_USER", 2)
    monkeypatch.setattr(settings, "SHARED_CARD_RATE_LIMIT_PER_HOUR", 100)

    # 他ユーザーのカードは削除されないことを確認する
    other_r = await client.post("/api/shared-cards", headers=H(test_other_user_token), files={"file": ("c.png", png(), "image/png")})
    assert other_r.status_code == 201
    other_cid = other_r.json()["id"]

    # 期限切れの行は上限カウント前に purge され、有効なカードを押し出さない
    r1 = await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("c.png", png(), "image/png")})
    assert r1.status_code == 201
    cid1 = r1.json()["id"]

    r2 = await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("c.png", png(), "image/png")})
    assert r2.status_code == 201
    cid2 = r2.json()["id"]

    # 1 枚目のファイルがディスク上で先に消えていても新しいアップロードを妨げない
    row1 = await db_session.get(SharedCard, cid1)
    assert row1 is not None
    os.remove(row1.file_path)

    r3 = await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("c.png", png(), "image/png")})
    assert r3.status_code == 201
    cid3 = r3.json()["id"]

    # cid1 は押し出され、cid2 と cid3 が残る
    assert (await db_session.get(SharedCard, cid1)) is None
    assert (await client.get(f"/c/{cid1}")).status_code == 404
    assert (await client.get(f"/c/{cid2}")).status_code == 200
    assert (await client.get(f"/c/{cid3}")).status_code == 200

    # 4 枚目で cid2 のファイルもディスクから消える
    row2 = await db_session.get(SharedCard, cid2)
    assert row2 is not None and os.path.exists(row2.file_path)
    path2 = row2.file_path

    r4 = await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("c.png", png(), "image/png")})
    assert r4.status_code == 201
    cid4 = r4.json()["id"]
    assert not os.path.exists(path2)
    assert (await db_session.get(SharedCard, cid2)) is None

    user_rows = (await db_session.execute(select(SharedCard).where(SharedCard.user_id == test_user.id))).scalars().all()
    assert {r.id for r in user_rows} == {cid3, cid4}
    assert len(os.listdir(tmp_path / "shared")) == 3  # test_user の 2 枚 + other_user の 1 枚
    assert (await db_session.get(SharedCard, other_cid)) is not None

    # 期限切れカードがある状態でも有効カードは押し出されない
    row3 = await db_session.get(SharedCard, cid3)
    row3.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    await db_session.commit()
    r5 = await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("c.png", png(), "image/png")})
    assert r5.status_code == 201
    cid5 = r5.json()["id"]
    user_rows = (await db_session.execute(select(SharedCard).where(SharedCard.user_id == test_user.id))).scalars().all()
    assert {r.id for r in user_rows} == {cid4, cid5}


async def test_shared_rejects_fake_prefix_truncated_and_bomb_png(
    client, test_user_token, db_session, billing_on, monkeypatch, tmp_path
):
    fake = b"\x89PNG\r\n\x1a\n" + b"not-a-valid-png-payload"
    assert (await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("fake.png", fake, "image/png")})).status_code == 422

    valid = png()
    assert (await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("trunc1.png", valid[:-10], "image/png")})).status_code == 422
    assert (await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("trunc2.png", valid[:24], "image/png")})).status_code == 422

    # DecompressionBombError も 422 で弾く
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10)
    assert (await client.post("/api/shared-cards", headers=H(test_user_token), files={"file": ("bomb.png", valid, "image/png")})).status_code == 422

    rows = (await db_session.execute(select(SharedCard))).scalars().all()
    assert rows == []
    assert not (tmp_path / "shared").exists() or os.listdir(tmp_path / "shared") == []
