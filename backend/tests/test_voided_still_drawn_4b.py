"""段 0 の 4b（利用者の決定 A、2026-12-08）: 引いた回を全部取り消したガチャも抽選済み。

取り消した記録は景品を指したまま残るので、確率に効く欄（重み・景品の削除など）は止め、画面の欄も隠す（can_edit=false）。
表示の連数（roll_count）は取り消しを除いたまま。まとめての移動も止める（#416）。削除は記録ごと消えるので今まで通り。
"""
from sqlalchemy import select

from app.models.gacha import GachaSet

H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731


async def _all_voided(client, h, pid, tid):
    """景品 2 つのガチャを 1 回引いて、その引きを取り消した状態にする。"""
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "取り消し", "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    ids = [(await client.post(f"{base}/prizes", json={"name": n, "weight": 1}, headers=h)).json()["id"] for n in ("A", "B")]
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    d = (await client.post(f"{base}/roll", json={"target_id": tid, "count": 3}, headers=h)).json()
    assert (await client.post(f"/api/projects/{pid}/draws/d{d['draw_id']}/void", headers=h)).status_code == 200
    return base, ids


async def test_all_voided_set_is_drawn(client, test_user_token, test_project, test_target):
    """全部取り消したガチャの has_rolls・can_edit は抽選済みの値。連数は取り消しを除いた 0。"""
    h = H(test_user_token)
    base, _ = await _all_voided(client, h, test_project.id, test_target.id)
    s = (await client.get(base, headers=h)).json()
    assert (s["has_rolls"], s["can_edit"], s["roll_count"]) == (True, False, 0)
    listed = (await client.get(f"/api/projects/{test_project.id}/gacha-sets", headers=h)).json()["items"]
    assert [(x["has_rolls"], x["can_edit"]) for x in listed if x["id"] == s["id"]] == [(True, False)]


async def test_all_voided_set_rejects_weight_change(client, test_user_token, test_project, test_target):
    """全部取り消したガチャでも重みの変更は 400（今までは通っていた）。"""
    h = H(test_user_token)
    base, ids = await _all_voided(client, h, test_project.id, test_target.id)
    r = await client.patch(f"{base}/prizes/{ids[0]}", json={"weight": 5}, headers=h)
    assert r.status_code == 400, r.text


async def test_bulk_change_skips_all_on_drawn_set(client, test_user_token, test_project, test_target):
    """まとめて操作（重み・等級・削除）も抽選済みのガチャでは何も変えず、全部 skipped で返す。"""
    h = H(test_user_token)
    base, ids = await _all_voided(client, h, test_project.id, test_target.id)
    before = [(p["id"], p["weight"]) for p in (await client.get(base, headers=h)).json()["prizes"]]
    for body in ({"ids": ids, "rate": 9}, {"ids": ids, "delete": True}):
        r = await client.patch(f"{base}/prizes/bulk", json=body, headers=h)
        assert r.status_code == 200 and r.json() == {"processed": [], "skipped": ids}, (body, r.text)
    assert [(p["id"], p["weight"]) for p in (await client.get(base, headers=h)).json()["prizes"]] == before


async def test_all_voided_fixed_set_cannot_convert_to_weight(client, db_session, test_user_token, test_project, test_target):
    """固定確率から重みへ写す操作（重みを書き換える）も、全部取り消したガチャでは 400。"""
    h = H(test_user_token)
    base, _ = await _all_voided(client, h, test_project.id, test_target.id)
    gs = await db_session.get(GachaSet, int(base.rsplit("/", 1)[1]))
    gs.probability_mode = "fixed"
    await db_session.commit()
    r = await client.post(f"{base}/to-weight", headers=h)
    assert r.status_code == 400 and "既にガチャ実行履歴" in r.json()["detail"], r.text


async def test_bulk_move_skips_all_voided_set(client, db_session, test_user_token, test_project, test_target):
    """全部取り消したガチャはまとめての移動から外し skipped で返す（#416: 取り消した記録が元のイベントのメンバーを指したまま残るため）。"""
    h = H(test_user_token)
    base, _ = await _all_voided(client, h, test_project.id, test_target.id)
    sid = int(base.rsplit("/", 1)[1])
    dst = (await client.post("/api/projects", json={"name": "移動先"}, headers=h)).json()["id"]
    r = await client.post(f"/api/projects/{test_project.id}/gacha-sets/bulk", json={"ids": [sid], "action": "move", "to_project_id": dst}, headers=h)
    assert r.status_code == 200 and r.json() == {"processed": [], "skipped": [sid]}, r.text
    assert await db_session.scalar(select(GachaSet.project_id).where(GachaSet.id == sid)) == test_project.id


async def test_bulk_delete_still_removes_all_voided_set(client, test_user_token, test_project, test_target):
    """まとめての削除は今まで通り、全部取り消したガチャも消す（記録ごと消えるため）。"""
    h = H(test_user_token)
    base, _ = await _all_voided(client, h, test_project.id, test_target.id)
    sid = int(base.rsplit("/", 1)[1])
    r = await client.post(f"/api/projects/{test_project.id}/gacha-sets/bulk", json={"ids": [sid], "action": "delete"}, headers=h)
    assert r.status_code == 200 and r.json() == {"processed": [sid], "skipped": []}, r.text
    assert (await client.get(base, headers=h)).status_code == 404
