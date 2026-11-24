"""受け取りページのデザイン・画像・索引（2026-11-24 段 8・9）。"""
import io
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image

from app.config import settings
from app.models.billing import Entitlement
from app.models.receive_link import ViewerReceiveLink


@pytest.fixture
def billing_on(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "BILLING_ENABLED", True)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))


async def _grant(db, user, tier):
    now = datetime.now(timezone.utc)
    e = Entitlement(user_id=user.id, tier=tier, source="admin", starts_at=now - timedelta(days=1), ends_at=now + timedelta(days=1))
    db.add(e)
    await db.commit()
    return e


def H(t):
    return {"Authorization": f"Bearer {t}"}


def png(exif=False):
    im = Image.new("RGB", (40, 30), (200, 10, 10))
    b = io.BytesIO()
    if exif:
        ex = Image.Exif(); ex[0x010F] = "CameraMaker"
        im.save(b, "JPEG", exif=ex)
    else:
        im.save(b, "PNG")
    return b.getvalue()


async def test_off_404(client, test_user_token):
    assert (await client.get("/api/theme", headers=H(test_user_token))).status_code == 404


async def test_free_cannot_set(client, test_user_token, billing_on):
    r = await client.put("/api/theme", headers=H(test_user_token), json={"tokens": {"accent": "#ff0000"}})
    assert r.status_code == 402


async def test_tokens_validated(client, test_user, test_user_token, db_session, billing_on):
    await _grant(db_session, test_user, 300)
    for bad in ({"accent": "red"}, {"font": "comic"}, {"script": "x"}, {"preset": "zzz"}):
        assert (await client.put("/api/theme", headers=H(test_user_token), json={"tokens": bad})).status_code == 422
    r = await client.put("/api/theme", headers=H(test_user_token), json={"tokens": {"accent": "#FF0000", "font": "rounded"}})
    assert r.json()["default"] == {"accent": "#ff0000", "font": "rounded"}


async def test_image_upload_webp_no_svg_limit_strips_exif(client, test_user, test_user_token, db_session, billing_on, monkeypatch):
    await _grant(db_session, test_user, 300)
    r = await client.post("/api/design-images", headers=H(test_user_token), files={"file": ("a.jpg", png(exif=True), "image/jpeg")})
    assert r.status_code == 201, r.text
    f = await client.get(r.json()["url"])
    im = Image.open(io.BytesIO(f.content))
    assert im.format == "WEBP" and not im.getexif()
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"></svg>'
    assert (await client.post("/api/design-images", headers=H(test_user_token), files={"file": ("a.svg", svg, "image/svg+xml")})).status_code == 422
    assert (await client.post("/api/design-images", headers=H(test_user_token), files={"file": ("a.png", b"notimage", "image/png")})).status_code == 422
    monkeypatch.setattr(settings, "DESIGN_IMAGES_MAX", 1)
    assert (await client.post("/api/design-images", headers=H(test_user_token), files={"file": ("b.png", png(), "image/png")})).status_code == 409


async def test_receive_page_theme_and_expiry(client, test_user, test_user_token, test_project, test_target, db_session, billing_on):
    e = await _grant(db_session, test_user, 300)
    await client.put("/api/theme", headers=H(test_user_token), json={"tokens": {"accent": "#112233"}})
    await client.put("/api/theme", headers=H(test_user_token), json={"tokens": {"accent": "#445566"}, "project_id": test_project.id})
    th = (await client.get(f"/api/download/{test_target.dl_token}/info")).json()["theme"]
    assert th["tokens"] == {"accent": "#445566"}  # プロジェクトの個別が先
    await client.put("/api/theme", headers=H(test_user_token), json={"tokens": None, "project_id": test_project.id})
    assert (await client.get(f"/api/download/{test_target.dl_token}/info")).json()["theme"]["tokens"] == {"accent": "#112233"}
    e.ends_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db_session.commit()
    assert (await client.get(f"/api/download/{test_target.dl_token}/info")).json()["theme"] is None  # 切れたら標準に、データは残る
    assert (await client.get("/api/theme", headers=H(test_user_token))).json()["default"] == {"accent": "#112233"}


async def test_index_design(client, test_user, test_user_token, test_other_user, test_other_user_token, test_target, db_session, billing_on):
    await _grant(db_session, test_user, 300)
    await client.put("/api/theme", headers=H(test_user_token), json={"tokens": {"accent": "#abcdef"}})
    link = ViewerReceiveLink(user_id=test_other_user.id, target_id=test_target.id, dl_token=test_target.dl_token)
    db_session.add(link)
    await db_session.commit()
    r = await client.put("/api/me/index-design", headers=H(test_other_user_token), json={"link_id": link.id})
    assert r.json()["theme"]["tokens"] == {"accent": "#abcdef"}
    assert (await client.get("/api/me/receive-links", headers=H(test_other_user_token))).status_code == 200  # 足したリンクは消えない
