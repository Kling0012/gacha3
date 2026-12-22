"""配信者がメンバー 1 人分の景品を ZIP で保存する（#387）。範囲は全部・ガチャ別・1 回の引き別（d<引き>・r<行>）。
持ち主だけ・受け取りリンクを出さない・取り消しを入れない・割当（#383）を反映・ストリームで流す。"""
import io
import zipfile
from datetime import datetime, timezone

from app.models.distribution import Distribution
from app.models.file import File
from app.models.gacha import DrawMode, GachaPrize, GachaRoll, GachaSet, GachaSetStatus, PrizeFileOverride
from app.models.project import Project, ProjectStatus
from app.services import roll_store


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _file(db, owner, tmp_path, name):
    p = tmp_path / name
    p.write_bytes(name.encode())
    f = File(owner_id=owner.id, filename=name, original_name=name, file_path=str(p), file_size=len(name.encode()),
             mime_type="image/png", uploaded_by=owner.id)
    db.add(f)
    await db.flush()
    return f


async def _set(db, project, name):
    gs = GachaSet(project_id=project.id, name=name, draw_mode=DrawMode.REPEATABLE.value, status=GachaSetStatus.ACTIVE.value)
    db.add(gs)
    await db.flush()
    return gs


async def _prize(db, gs, f, name=None, is_lose=False):
    p = GachaPrize(gacha_set_id=gs.id, file_id=f.id if f else None, name=name or (f.original_name if f else "ハズレ"), weight=1, is_lose=is_lose)
    db.add(p)
    await db.flush()
    return p


async def _draw(db, gs, target, prizes):
    return await roll_store.write_draw(db, gacha_set_id=gs.id, target_id=target.id,
                                       rolls=[{"gacha_prize_id": p.id, "roll_number": i + 1} for i, p in enumerate(prizes)])


async def _world(db, user, project, t1, t2, tmp_path):
    """ガチャ 1 で 2 回（a1・b1）、ガチャ 2 で 1 回（c2）引いた t1。t2 は d2 を引いた。t1 には共通のファイル common.png。"""
    g1, g2 = await _set(db, project, "ガチャ1"), await _set(db, project, "ガチャ2")
    a = await _prize(db, g1, await _file(db, user, tmp_path, "a1.png"))
    b = await _prize(db, g1, await _file(db, user, tmp_path, "b1.png"))
    c = await _prize(db, g2, await _file(db, user, tmp_path, "c2.png"))
    d = await _prize(db, g2, await _file(db, user, tmp_path, "d2.png"))
    lose = await _prize(db, g1, None, is_lose=True)
    common = await _file(db, user, tmp_path, "common.png")
    t1.common_files = [common.id]
    first = await _draw(db, g1, t1, [a, lose])
    second = await _draw(db, g1, t1, [b])
    third = await _draw(db, g2, t1, [c])
    theirs = await _draw(db, g2, t2, [d])
    await db.commit()
    return {"g1": g1, "g2": g2, "a": a, "first": first, "second": second, "third": third, "theirs": theirs}


async def _zip(client, token, project, target, **params):
    return await client.get(f"/api/projects/{project.id}/targets/{target.id}/prizes.zip", params=params, headers=_h(token))


def _names(r):
    return sorted(zipfile.ZipFile(io.BytesIO(r.content)).namelist())


async def test_all_scope_saves_every_file_the_member_receives(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)

    r = await _zip(client, test_user_token, test_project, test_target)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/zip"
    assert _names(r) == ["a1.png", "b1.png", "c2.png", "common.png"]


async def test_gacha_scope_saves_only_that_gacha(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    w = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)

    r = await _zip(client, test_user_token, test_project, test_target, gacha_set_id=w["g1"].id)
    assert r.status_code == 200
    assert _names(r) == ["a1.png", "b1.png"]


async def test_draw_scope_saves_only_that_draw(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    w = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)

    r = await _zip(client, test_user_token, test_project, test_target, draw=f"d{w['first'].id}")
    assert r.status_code == 200
    assert _names(r) == ["a1.png"]


async def test_old_form_draw_key_saves_that_bundle(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs = await _set(db_session, test_project, "古い形")
    a = await _prize(db_session, gs, await _file(db_session, test_user, tmp_path, "old_a.png"))
    b = await _prize(db_session, gs, await _file(db_session, test_user, tmp_path, "old_b.png"))
    at, later = datetime(2026, 1, 1, tzinfo=timezone.utc), datetime(2026, 1, 2, tzinfo=timezone.utc)
    first = GachaRoll(gacha_set_id=gs.id, target_id=test_target.id, gacha_prize_id=a.id, roll_number=1, rolled_at=at)
    db_session.add_all([first, GachaRoll(gacha_set_id=gs.id, target_id=test_target.id, gacha_prize_id=b.id, roll_number=2, rolled_at=later)])
    await db_session.commit()

    r = await _zip(client, test_user_token, test_project, test_target, draw=f"r{first.id}")
    assert r.status_code == 200
    assert _names(r) == ["old_a.png"]


async def test_voided_draw_is_not_saved(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    w = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    w["second"].voided_at = datetime.now(timezone.utc)
    await db_session.commit()

    assert _names(await _zip(client, test_user_token, test_project, test_target)) == ["a1.png", "c2.png", "common.png"]
    assert (await _zip(client, test_user_token, test_project, test_target, draw=f"d{w['second'].id}")).status_code == 404


async def test_override_is_reflected(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    w = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    special = await _file(db_session, test_user, tmp_path, "special.png")
    db_session.add(PrizeFileOverride(gacha_prize_id=w["a"].id, target_id=test_target.id, file_id=special.id))
    await db_session.commit()

    assert _names(await _zip(client, test_user_token, test_project, test_target, gacha_set_id=w["g1"].id)) == ["b1.png", "special.png"]


async def test_other_users_event_is_404(client, db_session, test_user, test_other_user_token, test_project, test_target, test_target2, tmp_path):
    await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)

    r = await _zip(client, test_other_user_token, test_project, test_target)
    assert r.status_code == 404


async def test_member_of_other_event_is_404(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    mine_too = Project(name="別のイベント", created_by=test_user.id, status=ProjectStatus.ACTIVE.value)
    db_session.add(mine_too)
    await db_session.commit()

    r = await _zip(client, test_user_token, mine_too, test_target)
    assert r.status_code == 404


async def test_draw_of_other_member_is_404(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    w = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)

    r = await _zip(client, test_user_token, test_project, test_target, draw=f"d{w['theirs'].id}")
    assert r.status_code == 404


async def test_response_does_not_expose_receive_link(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)

    r = await _zip(client, test_user_token, test_project, test_target)
    assert r.status_code == 200
    assert test_target.dl_token not in str(r.headers)
    assert test_target.dl_token.encode() not in r.content


async def test_saving_does_not_mark_member_as_received(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    dist = Distribution(project_id=test_project.id, target_id=test_target.id, file_ids=[], is_downloaded=False)
    db_session.add(dist)
    await db_session.commit()

    assert (await _zip(client, test_user_token, test_project, test_target)).status_code == 200
    # download_member_prizes closes the injected session before streaming, detaching `dist`
    dist = await db_session.get(Distribution, dist.id)
    assert dist is not None
    assert dist.is_downloaded is False


async def test_two_scopes_at_once_is_422(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    w = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)

    r = await _zip(client, test_user_token, test_project, test_target, gacha_set_id=w["g1"].id, draw=f"d{w['first'].id}")
    assert r.status_code == 422


async def test_zip_is_not_gzipped(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)

    r = await client.get(f"/api/projects/{test_project.id}/targets/{test_target.id}/prizes.zip",
                         headers={**_h(test_user_token), "Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert "content-encoding" not in r.headers


async def test_1200_small_files_stream_to_the_end(client, db_session, test_user, test_user_token, test_project, test_target, tmp_path):
    gs = await _set(db_session, test_project, "たくさん")
    prizes = [await _prize(db_session, gs, await _file(db_session, test_user, tmp_path, f"p{i:04}.txt")) for i in range(1200)]
    await _draw(db_session, gs, test_target, prizes)
    await db_session.commit()

    r = await _zip(client, test_user_token, test_project, test_target)
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    assert len(z.namelist()) == 1200
    assert z.testzip() is None


async def test_zip_is_not_kept_by_shared_caches(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    """URL が .zip で終わるので、CDN が拡張子で溜めてログインなしの人に返さないよう、保存させない（Dev の Cloudflare で再現）。"""
    await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)

    r = await _zip(client, test_user_token, test_project, test_target)
    assert r.status_code == 200
    assert "no-store" in r.headers["cache-control"] and "private" in r.headers["cache-control"]


async def test_refused_zip_is_not_kept_by_shared_caches(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    """断る応答（404）も溜めさせない。溜まると、引いた後も持ち主に古い 404 が返る。"""
    w = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)

    r = await _zip(client, test_user_token, test_project, test_target, draw=f"d{w['theirs'].id}")
    assert r.status_code == 404
    assert "no-store" in r.headers["cache-control"] and "private" in r.headers["cache-control"]
