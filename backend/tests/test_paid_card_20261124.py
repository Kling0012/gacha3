"""結果のカードの設定と共有ページ（2026-11-24 段 8）。"""
import io
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image
from sqlalchemy import select

from app.config import settings
from app.models.billing import Entitlement, SharedCard


@pytest.fixture
def billing_on(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "OAUTH_REDIRECT_BASE", "https://pon.example")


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
