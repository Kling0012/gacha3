"""受け取りページの応答に景品の種類（item_kind）を含める。画面の「試着」はこれで出す。"""
from app.models.file import File


async def test_dl_page_returns_item_kind(client, db_session, test_user_token, test_user, test_project, test_target):
    h = {"Authorization": f"Bearer {test_user_token}"}
    fids = []
    for name, kind in (("ring.png", "icon_ring"), ("plain.png", None)):
        f = File(owner_id=test_user.id, project_id=test_project.id, filename=name, original_name=name, file_path="",
                 file_size=10, mime_type="image/png", uploaded_by=test_user.id, file_type="file", item_kind=kind)
        db_session.add(f)
        await db_session.commit()
        fids.append(f.id)
    for fid in fids:
        r = await client.post(f"/api/projects/{test_project.id}/targets/{test_target.id}/common-files", json={"file_id": fid}, headers=h)
        assert r.status_code == 200, r.text
    d = (await client.get(f"/api/dl/{test_target.dl_token}")).json()
    assert {x["original_name"]: x["item_kind"] for x in d["common_files"]} == {"ring.png": "icon_ring", "plain.png": None}
