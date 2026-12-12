"""#580: 端末のガチャを取り込んで受け取りリンクが新しい参加へ移ったら、視聴者が「自分の景品」に足した行も新しい参加へ移す。

リンクそのものは同じまま開けるので、視聴者の一覧でも今まで通り開ける（status が ok）。
"""
from sqlalchemy import select

from app.models.receive_link import ViewerReceiveLink
from tests.test_import_keeps_device_link_123_4 import DEV, _doc


async def test_viewer_saved_device_link_survives_import(client, test_user_token, test_other_user_token, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    viewer = {"Authorization": f"Bearer {test_other_user_token}"}
    r = await client.post("/api/local-links", json={"device_key": DEV, "gacha_name": "夏ガチャ", "listener_name": "そら",
                                                    "draws": [{"local_id": "d1", "results": [{"name": "しおり"}]}]}, headers=h)
    assert r.status_code == 200, r.text
    tok = r.json()["dl_url"].rstrip("/").split("/")[-1]
    # 視聴者がそのリンクを「自分の景品」に足す
    r = await client.post("/api/me/receive-links", json={"link": f"https://x/dl/{tok}"}, headers=viewer)
    assert r.status_code == 201, r.text
    # 配信者が端末のガチャをアカウントへ取り込む（同じリンクが取り込んだリスナーへ移る）
    r = await client.post("/api/projects/import/local", json=_doc(device_key=DEV), headers=h)
    assert r.status_code == 201, r.text
    tid = r.json()["id_mappings"]["listeners"]["l1"]
    page = (await client.get(f"/api/dl/{tok}")).json()
    assert page.get("is_archived") is False  # リンク自体は開ける
    rows = (await client.get("/api/me/receive-links", headers=viewer)).json()
    assert len(rows) == 1
    # 同じリンクなので、視聴者の一覧でも開ける
    assert (rows[0]["status"], rows[0]["dl_url"]) == ("ok", f"/dl/{tok}"), rows[0]
    saved = (await db_session.scalars(select(ViewerReceiveLink))).all()
    assert [(s.target_id, s.dl_token) for s in saved] == [(tid, tok)]
