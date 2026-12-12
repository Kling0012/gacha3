"""サイト管理の利用者の削除で、ファイルの景品の当選（配布の gacha_set_id）や天井の付与があっても消せる（#538）。"""
from sqlalchemy import select, text

from app.models.gacha import DeferredPityGrant, GachaPityGrant, GachaPrize
from tests.test_delete_copied_source_446 import fk_on  # noqa: F401


def H(t):
    return {"Authorization": f"Bearer {t}"}


async def _count(db_session, sql, **params):
    return await db_session.scalar(text(sql), params)


async def test_delete_user_who_won_a_file_prize(fk_on, client, db_session, test_user, test_user_token, test_project,
                                                test_target, test_gacha_set_with_prizes, super_admin_token):
    uid, pid, sid, tid = test_user.id, test_project.id, test_gacha_set_with_prizes.id, test_target.id
    # 外れの重みを 0 にして、必ずファイルの景品が当たるようにする
    lose = await db_session.scalar(select(GachaPrize).where(GachaPrize.gacha_set_id == sid, GachaPrize.is_lose.is_(True)))
    lose.weight = 0
    await db_session.commit()
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{sid}/roll", json={"target_id": tid, "count": 1},
                          headers=H(test_user_token))
    assert r.status_code == 200, r.text
    assert await _count(db_session, "SELECT COUNT(*) FROM distributions WHERE gacha_set_id = :s", s=sid) == 1
    client.cookies.clear()  # 引いた人のログインを外し、サイト管理者として呼ぶ

    r = await client.delete(f"/api/auth/admin/users/{uid}", headers=H(super_admin_token))

    assert r.status_code == 200, r.text
    assert r.json()["deleted_projects"] == 1
    assert await _count(db_session, "SELECT COUNT(*) FROM users WHERE id = :u", u=uid) == 0
    assert await _count(db_session, "SELECT COUNT(*) FROM projects WHERE id = :p", p=pid) == 0
    assert await _count(db_session, "SELECT COUNT(*) FROM distributions WHERE project_id = :p", p=pid) == 0
    assert await _count(db_session, "SELECT COUNT(*) FROM gacha_sets WHERE id = :s", s=sid) == 0
    assert await _count(db_session, "SELECT COUNT(*) FROM targets WHERE project_id = :p", p=pid) == 0
    # この人が上げたファイルは今まで通り消える
    assert await _count(db_session, "SELECT COUNT(*) FROM files WHERE uploaded_by = :u", u=uid) == 0


async def test_delete_user_with_pity_grants(fk_on, client, db_session, test_user, test_project, test_target,
                                            test_gacha_set_with_prizes, super_admin_token):
    uid, pid, sid, tid = test_user.id, test_project.id, test_gacha_set_with_prizes.id, test_target.id
    prize_id = await db_session.scalar(
        select(GachaPrize.id).where(GachaPrize.gacha_set_id == sid, GachaPrize.is_lose.is_(False)))
    db_session.add(GachaPityGrant(gacha_set_id=sid, target_id=tid, gacha_prize_id=prize_id))
    db_session.add(DeferredPityGrant(gacha_set_id=sid, target_id=tid, gacha_prize_id=prize_id))
    await db_session.commit()

    r = await client.delete(f"/api/auth/admin/users/{uid}", headers=H(super_admin_token))

    assert r.status_code == 200, r.text
    assert await _count(db_session, "SELECT COUNT(*) FROM users WHERE id = :u", u=uid) == 0
    assert await _count(db_session, "SELECT COUNT(*) FROM projects WHERE id = :p", p=pid) == 0
    assert await _count(db_session, "SELECT COUNT(*) FROM gacha_pity_grants WHERE gacha_set_id = :s", s=sid) == 0
    assert await _count(db_session, "SELECT COUNT(*) FROM deferred_pity_grants WHERE gacha_set_id = :s", s=sid) == 0
    assert await _count(db_session, "SELECT COUNT(*) FROM gacha_sets WHERE id = :s", s=sid) == 0
