"""#275: 抽選済みのガチャでも、確率に効かない景品の欄は直せる（利用者の決定 Q1 A、2026-12-08）。

直せる: 名前・説明・ハズレの文言・在庫を持たないファイル同士の差し替え。前に引いた人の受け取りページ・履歴も
新しい名前・新しいファイルで出る（記録に名前の写しは持たない）。確率に効く欄（重み・等級・ハズレかどうか・pt・
ピックアップ・景品の追加と削除・ファイルの解除）と、在庫が絡む差し替えは今まで通り 400。
前に引いた記録の数・天井の累計・受け取りの件数は変わらない。
"""
import pytest
from sqlalchemy import select

from app.models.distribution import Distribution
from app.models.file import File

H = lambda t: {"Authorization": f"Bearer {t}"}  # noqa: E731


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*a, **k):
        return None
    monkeypatch.setattr(rl, "check_rate_limit", _allow)


async def _drawn(client, h, pid, tid, file_id=None):
    """当たり A（重み 1）とハズレ L（重み 0、出ない）のガチャを、tid が 2 連引いた状態にする（A が 2 回出る）。"""
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "直す", "draw_mode": "repeatable", "probability_mode": "weight", "show_rates": True}, headers=h)).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    a = (await client.post(f"{base}/prizes", json={"name": "A", "weight": 1, "file_id": file_id}, headers=h)).json()["id"]
    lose = (await client.post(f"{base}/prizes", json={"name": "L", "weight": 0, "is_lose": True, "lose_message": "また来てね"}, headers=h)).json()["id"]
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    assert (await client.post(f"{base}/roll", json={"target_id": tid, "count": 2}, headers=h)).status_code == 200
    return base, a, lose


async def test_names_save_after_draw_and_show_on_run_receive_and_rates(client, test_user_token, test_project, test_target):
    h, tok = H(test_user_token), test_target.dl_token
    base, a, lose = await _drawn(client, h, test_project.id, test_target.id)
    for pid_, body in ((a, {"name": "A 改", "description": "説明 改"}), (lose, {"lose_message": "次こそ"})):
        r = await client.patch(f"{base}/prizes/{pid_}", json=body, headers=h)
        assert r.status_code == 200, (body, r.text)
    prizes = {p["id"]: p for p in (await client.get(base, headers=h)).json()["prizes"]}
    assert (prizes[a]["name"], prizes[a]["description"], prizes[lose]["lose_message"]) == ("A 改", "説明 改", "次こそ")
    page = (await client.get(f"/api/dl/{tok}")).json()
    assert [x["original_name"] for x in page["pending_entries"]] == ["A 改"]
    assert {p["name"] for p in page["rates"][0]["prizes"]} == {"A 改", "L"}
    hist = (await client.get(f"/api/download/{tok}/gacha-history")).json()["sets"][0]["rolls"]
    assert [x["prize_name"] for x in hist] == ["A 改", "A 改"]


async def test_swap_file_without_stock_after_draw(client, db_session, test_user_token, test_project, test_target, test_file, test_file2):
    """在庫を持たないファイル同士は差し替えられ、前に当てた人の受け取りページ・配布に新しいファイルが出て、古いファイルは出ない。"""
    h, tok = H(test_user_token), test_target.dl_token
    base, a, _ = await _drawn(client, h, test_project.id, test_target.id, file_id=test_file.id)
    r = await client.patch(f"{base}/prizes/{a}", json={"file_id": test_file2.id}, headers=h)
    assert r.status_code == 200 and r.json()["file_id"] == test_file2.id, r.text
    page = (await client.get(f"/api/dl/{tok}")).json()
    assert [x["id"] for x in page["files"]] == [test_file2.id]
    info = (await client.get(f"/api/download/{tok}/info")).json()
    assert [x["id"] for x in info["files"]] == [test_file2.id]
    assert (await client.get(f"/api/download/{tok}/file/{test_file.id}")).status_code == 404
    dist = (await db_session.execute(select(Distribution).where(Distribution.target_id == test_target.id))).scalar_one()
    await db_session.refresh(dist)
    assert dist.file_ids == [test_file2.id]


async def test_swap_file_with_stock_rejected_after_draw(client, db_session, test_user_token, test_project, test_target, test_file, test_file2):
    """今のファイルか新しいファイルのどちらかが在庫を持つ時の差し替えは 400。"""
    h = H(test_user_token)
    base, a, _ = await _drawn(client, h, test_project.id, test_target.id, file_id=test_file.id)
    for has_stock, other in ((test_file2, test_file), (test_file, test_file2)):
        (await db_session.get(File, has_stock.id)).stock_quantity = 5
        (await db_session.get(File, other.id)).stock_quantity = None
        await db_session.commit()
        cur = next(p for p in (await client.get(base, headers=h)).json()["prizes"] if p["id"] == a)["file_id"]
        new = test_file2.id if cur == test_file.id else test_file.id
        r = await client.patch(f"{base}/prizes/{a}", json={"file_id": new}, headers=h)
        assert r.status_code == 400 and "在庫" in r.json()["detail"], (has_stock.id, r.text)


async def test_probability_fields_still_rejected_after_draw(client, test_user_token, test_project, test_target, test_file):
    """確率に効く欄・景品の追加と削除・ファイルの解除は、抽選済みでは 400。"""
    h = H(test_user_token)
    base, a, lose = await _drawn(client, h, test_project.id, test_target.id, file_id=test_file.id)
    tag = (await client.post(f"/api/projects/{test_project.id}/tags", json={"name": "SSR", "gacha_set_id": int(base.rsplit('/', 1)[1])}, headers=h)).json()["id"]
    for body in ({"weight": 3}, {"tag_id": tag}, {"is_lose": True}, {"is_pickup": True}, {"point_value": 5},
                 {"file_id": None}, {"name": "別名", "weight": 3}):
        r = await client.patch(f"{base}/prizes/{a}", json=body, headers=h)
        assert r.status_code == 400 and "既にガチャ実行履歴" in r.json()["detail"], (body, r.text)
    assert (await client.patch(f"{base}/prizes/{lose}", json={"is_lose": False}, headers=h)).status_code == 400
    assert (await client.post(f"{base}/prizes", json={"name": "B", "weight": 1}, headers=h)).status_code == 400
    assert (await client.delete(f"{base}/prizes/{a}", headers=h)).status_code == 400


async def test_edits_after_draw_keep_counts(client, test_user_token, test_project, test_target, test_file, test_file2):
    """直しても、引いた記録の数・天井の累計・受け取りの件数は変わらない。"""
    h, tok = H(test_user_token), test_target.dl_token
    base, a, lose = await _drawn(client, h, test_project.id, test_target.id, file_id=test_file.id)

    async def counts():
        s = (await client.get(base, headers=h)).json()
        prog = (await client.get(f"{base}/progress?target_id={test_target.id}", headers=h)).json()
        page = (await client.get(f"/api/dl/{tok}")).json()
        return s["roll_count"], prog["rolls"], len(page["files"]) + len(page["text_entries"]) + len(page["pending_entries"])

    before = await counts()
    assert before == (2, 2, 1)
    for pid_, body in ((a, {"name": "A 改"}), (a, {"file_id": test_file2.id}), (lose, {"lose_message": "次こそ"})):
        assert (await client.patch(f"{base}/prizes/{pid_}", json=body, headers=h)).status_code == 200, body
    assert await counts() == before
