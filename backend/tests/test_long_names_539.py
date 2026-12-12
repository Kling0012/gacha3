"""255 文字近くの長い名前でも、メンバーを外す・ガチャをコピーすると名前が 255 文字に収まる（#539）。

SQLite は VARCHAR の長さを確かめないので、保存した名前の文字数を直接確かめる。
"""
from sqlalchemy import text


def H(t):
    return {"Authorization": f"Bearer {t}"}


NAME_MAX = 255


async def _add_target(client, h, pid, name):
    r = await client.post(f"/api/projects/{pid}/targets", json={"name": name}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_archive_target_with_255_char_name_fits(client, db_session, test_user_token, test_project):
    h, pid = H(test_user_token), test_project.id
    name = "あ" * NAME_MAX
    tid = await _add_target(client, h, pid, name)

    r = await client.delete(f"/api/projects/{pid}/targets/{tid}", headers=h)

    assert r.status_code == 200, r.text
    assert r.json()["archived_name"] == name
    stored, archived = (await db_session.execute(
        text("SELECT name, archived_name FROM targets WHERE id = :t"), {"t": tid})).one()
    assert len(stored) <= NAME_MAX
    assert stored != name and "_archived_" in stored
    assert archived == name  # 元の名前は切らずに残す
    # 外したあとは同じ名前でまた入れられる
    await _add_target(client, h, pid, name)


async def test_archive_target_with_short_name_keeps_whole_name(client, db_session, test_user_token, test_project):
    h, pid = H(test_user_token), test_project.id
    tid = await _add_target(client, h, pid, "みじかい")

    r = await client.delete(f"/api/projects/{pid}/targets/{tid}", headers=h)

    assert r.status_code == 200, r.text
    stored = await db_session.scalar(text("SELECT name FROM targets WHERE id = :t"), {"t": tid})
    assert stored.startswith("みじかい_archived_")


async def _add_set(client, h, pid, name):
    r = await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": name, "draw_mode": "repeatable"}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def test_copy_gacha_with_255_char_name_fits(client, db_session, test_user_token, test_project):
    h, pid = H(test_user_token), test_project.id
    sid = await _add_set(client, h, pid, "い" * NAME_MAX)

    r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/copy", json={}, headers=h)

    assert r.status_code == 201, r.text
    new_id = r.json()["id"]
    stored = await db_session.scalar(text("SELECT name FROM gacha_sets WHERE id = :s"), {"s": new_id})
    assert len(stored) <= NAME_MAX
    assert stored.endswith(" のコピー")
    assert r.json()["name"] == stored


async def test_copy_gacha_short_name_keeps_whole_name(client, test_user_token, test_project):
    h, pid = H(test_user_token), test_project.id
    sid = await _add_set(client, h, pid, "ガチャ")

    r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/copy", json={}, headers=h)

    assert r.status_code == 201, r.text
    assert r.json()["name"] == "ガチャ のコピー"


async def test_copy_gacha_name_length_is_checked(client, test_user_token, test_project):
    h, pid = H(test_user_token), test_project.id
    sid = await _add_set(client, h, pid, "ガチャ")

    r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/copy", json={"name": "う" * (NAME_MAX + 1)}, headers=h)
    assert r.status_code == 422, r.text

    r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/copy",
                          json={"name": "う" * NAME_MAX, "draw_mode": "repeatable"}, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["name"] == "う" * NAME_MAX
