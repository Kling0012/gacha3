"""景品の仮置き（2026-11-22 利用者決定）。

ファイル無しで当たりの景品を作れる・そのまま引ける・受け取りページでは名前と「準備中」・
後からファイルを設定すると同じリンクで中身が出る・交換の天井で選べる・肩書き（text のファイル）や
古い作りのファイル無しの景品の見え方は変えない。
"""
from sqlalchemy import select

from app.models.distribution import Distribution
from app.models.gacha import GachaPrize


async def _set(client, h, pid, name="仮置き"):
    s = (await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": name, "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)).json()
    return f"/api/projects/{pid}/gacha-sets/{s['id']}", s["id"]


async def _page(client, target):
    return (await client.get(f"/api/dl/{target.dl_token}")).json()


async def test_placeholder_drawn_shows_pending_then_file_after_attach(client, test_user_token, test_project, test_target, test_file, db_session):
    h = {"Authorization": f"Bearer {test_user_token}"}
    base, _ = await _set(client, h, test_project.id)
    r = await client.post(f"{base}/prizes", json={"name": "サイン色紙", "weight": 10}, headers=h)
    assert r.status_code == 201, r.text
    prize = r.json()
    assert prize["is_pending"] is True and prize["file_id"] is None
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200

    # 仮置きのまま引ける
    d = await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 3}, headers=h)
    assert d.status_code == 200, d.text

    page = await _page(client, test_target)
    assert [x["original_name"] for x in page["pending_entries"]] == ["サイン色紙"]
    assert page["files"] == [] and page["text_entries"] == []  # 古い読み手が保存ボタンを出さない
    assert page["total_files"] == 0

    # 引いた後でも、ファイルの設定だけはできる
    r = await client.patch(f"{base}/prizes/{prize['id']}", json={"file_id": test_file.id}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["is_pending"] is False

    page = await _page(client, test_target)
    assert page["pending_entries"] == []
    assert [x["id"] for x in page["files"]] == [test_file.id]
    dist = (await db_session.execute(select(Distribution).where(Distribution.target_id == test_target.id))).scalar_one_or_none()
    if dist is not None:
        await db_session.refresh(dist)
        assert test_file.id in dist.file_ids


async def test_other_edits_after_draw_still_rejected(client, test_user_token, test_project, test_target, test_file):
    h = {"Authorization": f"Bearer {test_user_token}"}
    base, _ = await _set(client, h, test_project.id)
    prize = (await client.post(f"{base}/prizes", json={"name": "仮", "weight": 10}, headers=h)).json()
    await client.post(f"{base}/activate", headers=h)
    await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 1}, headers=h)
    # 名前は引いた後も直せる（#275）。確率に効く欄と一緒に送ると全体を断る
    for body in ({"weight": 3}, {"file_id": test_file.id, "weight": 3}):
        r = await client.patch(f"{base}/prizes/{prize['id']}", json=body, headers=h)
        assert r.status_code == 400, (body, r.text)


async def test_file_with_stock_cannot_be_swapped_after_draw(client, db_session, test_user_token, test_project, test_target, test_file, test_file2):
    """在庫を持たないファイル同士の差し替えは引いた後もできる（#275）。在庫が絡む差し替えは断る"""
    h = {"Authorization": f"Bearer {test_user_token}"}
    test_file2.stock_quantity = 1
    await db_session.commit()
    base, _ = await _set(client, h, test_project.id)
    prize = (await client.post(f"{base}/prizes", json={"name": "画像", "weight": 10, "file_id": test_file.id}, headers=h)).json()
    assert prize["is_pending"] is False
    await client.post(f"{base}/activate", headers=h)
    await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 1}, headers=h)
    r = await client.patch(f"{base}/prizes/{prize['id']}", json={"file_id": test_file2.id}, headers=h)
    assert r.status_code == 400


async def test_remove_file_makes_placeholder(client, test_user_token, test_project, test_file):
    h = {"Authorization": f"Bearer {test_user_token}"}
    base, _ = await _set(client, h, test_project.id)
    prize = (await client.post(f"{base}/prizes", json={"name": "画像", "weight": 10, "file_id": test_file.id}, headers=h)).json()
    r = await client.patch(f"{base}/prizes/{prize['id']}", json={"file_id": None}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["file_id"] is None and r.json()["is_pending"] is True


async def test_legacy_fileless_prize_keeps_old_look(client, test_user_token, test_project, test_target, db_session):
    """古い作りのファイル無しの景品（is_placeholder false）は、今まで通りテキストとして出る"""
    h = {"Authorization": f"Bearer {test_user_token}"}
    base, sid = await _set(client, h, test_project.id)
    db_session.add(GachaPrize(gacha_set_id=sid, name="昔の景品", weight=10, is_lose=False, file_id=None))
    await db_session.commit()
    await client.post(f"{base}/activate", headers=h)
    await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 1}, headers=h)
    page = await _page(client, test_target)
    assert page["pending_entries"] == []
    assert [x["original_name"] for x in page["text_entries"]] == ["昔の景品"]
    s = (await client.get(base, headers=h)).json()
    assert [p["is_pending"] for p in s["prizes"]] == [False]


async def test_title_text_prize_is_not_pending(client, test_user_token, test_project, test_target):
    h = {"Authorization": f"Bearer {test_user_token}"}
    base, _ = await _set(client, h, test_project.id)
    fid = (await client.post(f"/api/projects/{test_project.id}/files/text", json={"label": "肩書き", "content": "最強の人"}, headers=h)).json()["id"]
    prize = (await client.post(f"{base}/prizes", json={"name": "肩書き", "weight": 10, "file_id": fid}, headers=h)).json()
    assert prize["is_pending"] is False
    await client.post(f"{base}/activate", headers=h)
    await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 1}, headers=h)
    page = await _page(client, test_target)
    assert page["pending_entries"] == []
    assert [x["text_content"] for x in page["text_entries"]] == ["最強の人"]


async def test_choice_pity_can_give_placeholder(client, test_user_token, test_project, test_target):
    """交換の天井: 仮置きの景品も候補に入り、選ぶと受け取りページに「準備中」で出る"""
    h = {"Authorization": f"Bearer {test_user_token}"}
    base, _ = await _set(client, h, test_project.id)
    await client.post(f"{base}/prizes", json={"name": "ハズレ", "weight": 1000, "is_lose": True, "lose_message": "x"}, headers=h)
    pend = (await client.post(f"{base}/prizes", json={"name": "後で渡す", "weight": 0}, headers=h)).json()
    r = await client.patch(base, json={"pity_enabled": True, "pity_rules": [{"type": "every_n", "index": 0, "every_n": 2, "quantity": 1, "reward": "choice"}]}, headers=h)
    assert r.status_code == 200, r.text
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    d = (await client.post(f"{base}/roll", json={"target_id": test_target.id, "count": 2}, headers=h)).json()
    assert d["pity_pending"] == 1  # 当たりが仮置きしか無くても交換待ちが出来る
    g = (await client.get(f"{base}/pity-grants?status=pending", headers=h)).json()["items"]
    r = await client.post(f"{base}/pity-grants/{g[0]['id']}/choose", json={"prize_id": pend["id"]}, headers=h)
    assert r.status_code == 200, r.text
    page = await _page(client, test_target)
    assert [x["original_name"] for x in page["pending_entries"]] == ["後で渡す"]


async def test_copy_set_keeps_placeholder(client, test_user_token, test_project):
    h = {"Authorization": f"Bearer {test_user_token}"}
    base, _ = await _set(client, h, test_project.id)
    await client.post(f"{base}/prizes", json={"name": "仮", "weight": 10}, headers=h)
    r = await client.post(f"{base}/copy", json={"name": "写し"}, headers=h)
    assert r.status_code in (200, 201), r.text
    new_id = r.json()["id"]
    s = (await client.get(f"/api/projects/{test_project.id}/gacha-sets/{new_id}", headers=h)).json()
    assert [p["is_pending"] for p in s["prizes"]] == [True]
