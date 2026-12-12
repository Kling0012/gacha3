"""デザインの画像を消したら配色からも外す（#499）。"""
from sqlalchemy import text

from tests.test_paid_theme_20261124 import H, _grant, billing_on, png  # noqa: F401


async def _upload(client, token):
    r = await client.post("/api/design-images", headers=H(token), files={"file": ("a.png", png(), "image/png")})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_deleting_image_clears_it_from_themes(client, test_user, test_user_token, test_project, test_target, db_session, billing_on):
    await _grant(db_session, test_user, 300)
    img = await _upload(client, test_user_token)
    assert (await client.put("/api/theme", headers=H(test_user_token), json={"tokens": {"accent": "#112233", "bg_image_id": img}})).status_code == 200
    assert (await client.put("/api/theme", headers=H(test_user_token),
                             json={"tokens": {"accent": "#445566", "bg_image_id": img}, "project_id": test_project.id})).status_code == 200
    th = (await client.get(f"/api/download/{test_target.dl_token}/info")).json()["theme"]
    assert th["bg_url"] == f"/api/design-images/{img}/file"

    assert (await client.delete(f"/api/design-images/{img}", headers=H(test_user_token))).status_code == 204

    th = (await client.get(f"/api/download/{test_target.dl_token}/info")).json()["theme"]
    assert th["bg_url"] is None
    assert th["tokens"] == {"accent": "#445566"}
    got = (await client.get("/api/theme", headers=H(test_user_token))).json()
    assert got["default"] == {"accent": "#112233"}
    assert got["projects"][str(test_project.id)] == {"accent": "#445566"}
    # 編集の画面が返した中身のまま保存し直せる
    again = await client.put("/api/theme", headers=H(test_user_token),
                             json={"tokens": {**got["projects"][str(test_project.id)], "accent": "#ff0000"}, "project_id": test_project.id})
    assert again.status_code == 200, again.text


async def test_old_dangling_image_id_is_not_shown(client, test_user, test_user_token, test_target, db_session, billing_on):
    """前に消した画像の id が既に残っている配色も、背景を壊さず、編集の画面にも渡さない。"""
    await _grant(db_session, test_user, 300)
    img = await _upload(client, test_user_token)
    await client.put("/api/theme", headers=H(test_user_token), json={"tokens": {"accent": "#112233", "bg_image_id": img}})
    await db_session.execute(text("DELETE FROM design_images WHERE id = :i"), {"i": img})
    await db_session.commit()
    db_session.expunge_all()

    th = (await client.get(f"/api/download/{test_target.dl_token}/info")).json()["theme"]
    assert th["bg_url"] is None
    assert (await client.get("/api/theme", headers=H(test_user_token))).json()["default"] == {"accent": "#112233"}


async def test_deleting_other_image_keeps_theme_background(client, test_user, test_user_token, test_target, db_session, billing_on):
    await _grant(db_session, test_user, 300)
    keep = await _upload(client, test_user_token)
    drop = await _upload(client, test_user_token)
    await client.put("/api/theme", headers=H(test_user_token), json={"tokens": {"bg_image_id": keep}})
    assert (await client.delete(f"/api/design-images/{drop}", headers=H(test_user_token))).status_code == 204
    th = (await client.get(f"/api/download/{test_target.dl_token}/info")).json()["theme"]
    assert th["bg_url"] == f"/api/design-images/{keep}/file"
