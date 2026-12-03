"""イベントのガチャの並びと、既存のガチャをイベントへ取り込む（#356）。

単体のガチャは #346 案 A: projects.is_solo=true の隠れたイベント 1 行に、ガチャちょうど 1 個。
作る API はまだ無い（#346 は設計待ち）ので、試験ではふつうのイベントを作ってから is_solo を立てる。
"""
import pytest
from sqlalchemy import func, select, update

from datetime import datetime, timezone

from app.models.distribution import Distribution
from app.models.gacha import GachaDrawLog, GachaPrize, GachaSet
from app.models.listener import ListenerPtEntry
from app.models.prize_tag import PrizeTag
from app.models.project import Project
from app.models.target import Target
from tests.test_compact_draws_20261122 import to_legacy
from tests.test_p0_integration import _setup


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _event(client, h, name):
    r = await client.post("/api/projects", json={"name": name}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _gacha(client, h, pid, name):
    r = await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": name, "draw_mode": "repeatable", "probability_mode": "weight"}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _names(client, h, pid, **params):
    r = await client.get(f"/api/projects/{pid}/gacha-sets", params=params, headers=h)
    assert r.status_code == 200, r.text
    return [s["name"] for s in r.json()["items"]]


async def _make_solo(db, pid):
    await db.execute(update(Project).where(Project.id == pid).values(is_solo=True))
    await db.commit()


async def _import(client, h, pid, *items):
    return await client.post(f"/api/projects/{pid}/gacha-sets/import",
                             json={"items": [{"gacha_set_id": s, "mode": m} for s, m in items]}, headers=h)


# ---- 並び ----

async def test_order_is_used_by_every_list_and_new_gacha_goes_last(client, test_user_token, test_project, db_session):
    h, pid = _h(test_user_token), test_project.id
    a, b, c = [await _gacha(client, h, pid, n) for n in ("A", "B", "C")]
    assert await _names(client, h, pid) == ["A", "B", "C"]

    r = await client.put(f"/api/projects/{pid}/gacha-sets/order", json={"ids": [c, a, b]}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json() == {"ids": [c, a, b]}
    items = (await client.get(f"/api/projects/{pid}/gacha-sets", headers=h)).json()["items"]
    assert [(s["name"], s["sort_order"]) for s in items] == [("C", 0), ("A", 1), ("B", 2)]
    # 回す画面（終えた物も含む一覧）・履歴の絞り込み・公開ページも同じ順
    assert await _names(client, h, pid, include_distributed="true") == ["C", "A", "B"]
    hist = (await client.get(f"/api/projects/{pid}/gacha-history/gacha-sets", headers=h)).json()["items"]
    assert [s["name"] for s in hist] == ["C", "A", "B"]
    await db_session.execute(update(GachaSet).where(GachaSet.project_id == pid).values(status="active"))
    await db_session.commit()
    pub = (await client.get(f"/api/public/projects/{pid}")).json()["sets"]
    assert [s["name"] for s in pub] == ["C", "A", "B"]
    # ほかの並びは指定した時だけ
    assert await _names(client, h, pid, sort="name") == ["A", "B", "C"]

    # 新しく作った物・コピーした物は最後
    await _gacha(client, h, pid, "D")
    r = await client.post(f"/api/projects/{pid}/gacha-sets/{c}/copy", json={"name": "C2"}, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["sort_order"] == 4
    assert await _names(client, h, pid) == ["C", "A", "B", "D", "C2"]


async def test_order_rejects_missing_extra_duplicate_and_other_users(client, test_user_token, test_other_user_token, test_project, db_session):
    h, pid = _h(test_user_token), test_project.id
    a, b = await _gacha(client, h, pid, "A"), await _gacha(client, h, pid, "B")
    x = await _gacha(client, h, await _event(client, h, "別"), "X")
    for ids in ([a], [a, b, x], [a, b, b], [a, a, b], [b, x], []):
        r = await client.put(f"/api/projects/{pid}/gacha-sets/order", json={"ids": ids}, headers=h)
        assert r.status_code == 422, (ids, r.text)
    # 終えたガチャも並びに入れる（抜けたら 422）
    await db_session.execute(update(GachaSet).where(GachaSet.id == b).values(status="distributed"))
    await db_session.commit()
    assert (await client.put(f"/api/projects/{pid}/gacha-sets/order", json={"ids": [a]}, headers=h)).status_code == 422
    assert (await client.put(f"/api/projects/{pid}/gacha-sets/order", json={"ids": [b, a]}, headers=h)).status_code == 200
    # 他人のイベントは 404 で、並びは変わらない
    r = await client.put(f"/api/projects/{pid}/gacha-sets/order", json={"ids": [a, b]}, headers=_h(test_other_user_token))
    assert r.status_code == 404
    assert await _names(client, h, pid, include_distributed="true") == ["B", "A"]


async def test_bulk_move_puts_sets_last(client, test_user_token):
    h = _h(test_user_token)
    src, dst = await _event(client, h, "元"), await _event(client, h, "先")
    s1 = await _gacha(client, h, src, "移す")
    for n in ("D1", "D2"):
        await _gacha(client, h, dst, n)
    r = await client.post(f"/api/projects/{src}/gacha-sets/bulk", json={"ids": [s1], "action": "move", "to_project_id": dst}, headers=h)
    assert r.json()["processed"] == [s1]
    assert await _names(client, h, dst) == ["D1", "D2", "移す"]


# ---- 取り込み: move（単体のガチャ） ----

async def _solo_with_records(client, token, db, user_id):
    """引いた記録・天井の交換待ち・受け取り・直した記録・分ける前の等級を持つ単体のガチャ。"""
    h = _h(token)
    solo = await _event(client, h, "単体の置き場")
    base, _, ids = await _setup(client, token, solo, rules=lambda **k: [{"type": "every_n", "index": 0, "every_n": 5, "quantity": 1, "reward": "choice"}])
    sid = int(base.rsplit("/", 1)[1])
    tj = (await client.post(f"/api/projects/{solo}/targets", json={"name": "ほのか"}, headers=h)).json()
    t = tj["id"]
    for n in (7, 6):
        r = await client.post(f"{base}/roll", json={"target_id": t, "count": n}, headers=h)
        assert r.status_code == 200, r.text
    # 景品が分ける前の残り（イベント単位の等級）を指している古い形
    leg = PrizeTag(project_id=solo, gacha_set_id=None, name="LEG", sort_order=9)
    db.add(leg)
    await db.flush()
    await db.execute(update(GachaPrize).where(GachaPrize.id == ids["rare"]["id"]).values(tag_id=leg.id))
    db.add(GachaDrawLog(project_id=solo, target_id=t, action="void", user_id=user_id))
    db.add(Distribution(project_id=solo, target_id=t, gacha_set_id=sid, file_ids=[]))
    db.add(ListenerPtEntry(listener_id=tj["listener_id"], owner_id=user_id, occurred_at=datetime.now(timezone.utc), pt=500, memo="入金"))
    await db.execute(update(Project).where(Project.id == solo).values(is_solo=True))
    await db.commit()
    return solo, sid, tj, leg.id, ids


async def _snapshot(client, h, db, pid, sid, tj):
    t = tj["id"]
    # 受け取りページ（ログイン不要の口）と、メンバーの pt の記録
    dl = (await client.get(f"/api/dl/{tj['dl_token']}")).json()
    pt_rows = (await db.execute(select(func.count(ListenerPtEntry.id), func.sum(ListenerPtEntry.pt))
                                .where(ListenerPtEntry.listener_id == tj["listener_id"]))).one()
    prog = (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}/progress", params={"target_id": t}, headers=h)).json()
    summ = (await client.get(f"/api/projects/{pid}/targets/{t}/gacha-summary", params={"gacha_set_id": sid}, headers=h)).json()
    hist = (await client.get(f"/api/projects/{pid}/gacha-history/draws", headers=h)).json()
    pend = (await client.get(f"/api/projects/{pid}/gacha-sets/{sid}/pity-grants", params={"status": "pending"}, headers=h)).json()["items"]
    return {"progress": prog, "summary": summ, "history": (hist["total"], hist.get("summary")),
            "pending": sorted(g["id"] for g in pend), "receive": dl, "pt": tuple(pt_rows)}


@pytest.mark.parametrize("legacy", [False, True], ids=["compact", "legacy"])
async def test_import_move_carries_records_and_keeps_counts(client, test_user_token, test_other_user_token, test_user, db_session, legacy):
    h, uid = _h(test_user_token), test_user.id
    solo, sid, tj, leg_id, ids = await _solo_with_records(client, test_user_token, db_session, uid)
    t = tj["id"]
    # 巻き込まれてはいけない行: 自分の別のイベントと、他人のイベント
    mine = await _event(client, h, "別")
    mine_t = (await client.post(f"/api/projects/{mine}/targets", json={"name": "別の人"}, headers=h)).json()["id"]
    ho = _h(test_other_user_token)
    theirs = await _event(client, ho, "他人")
    their_t = (await client.post(f"/api/projects/{theirs}/targets", json={"name": "他人の人"}, headers=ho)).json()["id"]
    await _gacha(client, ho, theirs, "他人のガチャ")
    if legacy:
        await to_legacy(db_session)

    dst = await _event(client, h, "先")
    await client.post(f"/api/projects/{dst}/tags", json={"name": "N"}, headers=h)
    await _gacha(client, h, dst, "既存")
    before = await _snapshot(client, h, db_session, solo, sid, tj)
    assert before["progress"]["rolls"] == 13 and len(before["pending"]) == 2 and before["pt"][0] >= 1
    assert before["receive"].get("files") is not None or before["receive"].get("text_entries"), before["receive"]

    src = {i["gacha_set_id"]: i for i in (await client.get(f"/api/projects/{dst}/gacha-sets/import-sources", headers=h)).json()["items"]}
    assert src[sid]["mode"] == "move" and src[sid]["project_name"] is None and src[sid]["roll_count"] == 13
    assert src[sid]["tag_names"] == ["N", "SSR", "LEG"] and src[sid]["new_tag_names"] == ["SSR", "LEG"]

    r = await _import(client, h, dst, (sid, "move"))
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["added_tag_names"] == ["SSR", "LEG"]
    [s] = j["items"]
    assert (s["id"], s["project_id"], s["status"], s["sort_order"], s["roll_count"]) == (sid, dst, "draft", 1, 13)
    assert await _names(client, h, dst) == ["既存", "通し"]

    # 記録・天井の数え・pt・交換待ちは、移した先のイベントから見て同じ
    after = await _snapshot(client, h, db_session, dst, sid, tj)
    assert after == before
    # 関連行はすべて移った先のイベント。景品は自分の等級を指す
    assert (await db_session.get(Target, t)).project_id == dst
    assert set((await db_session.scalars(select(Distribution.project_id).where(Distribution.target_id == t))).all()) == {dst}
    assert set((await db_session.scalars(select(GachaDrawLog.project_id).where(GachaDrawLog.target_id == t))).all()) == {dst}
    own = (await db_session.execute(select(PrizeTag.name, PrizeTag.project_id).where(PrizeTag.gacha_set_id == sid))).all()
    assert sorted(own) == sorted([("N", dst), ("SSR", dst), ("LEG", dst)])
    rare_tag = await db_session.scalar(select(PrizeTag).join(GachaPrize, GachaPrize.tag_id == PrizeTag.id).where(GachaPrize.id == ids["rare"]["id"]))
    assert (rare_tag.name, rare_tag.gacha_set_id, rare_tag.project_id) == ("LEG", sid, dst)
    # 分ける前の等級は隠れたイベントに残る。隠れたイベントの行は消さない（空になる）
    assert (await db_session.get(PrizeTag, leg_id)).project_id == solo
    assert await db_session.get(Project, solo) is not None
    assert await db_session.scalar(select(func.count(GachaSet.id)).where(GachaSet.project_id == solo)) == 0
    # ほかのイベントの行は変わらない
    assert (await db_session.get(Target, mine_t)).project_id == mine
    assert (await db_session.get(Target, their_t)).project_id == theirs
    # 候補から消える
    left = (await client.get(f"/api/projects/{dst}/gacha-sets/import-sources", headers=h)).json()["items"]
    assert sid not in [i["gacha_set_id"] for i in left]


# ---- 取り込み: copy ----

async def test_import_batch_moves_and_copy_are_ordered_last(client, test_user_token, db_session):
    """まとめて取り込む: move 2 件と copy 1 件は、並びの最後から 1 つずつ続けて入る。"""
    h = _h(test_user_token)
    solo1 = await _event(client, h, "単体 1")
    s1 = await _gacha(client, h, solo1, "単体A")
    solo2 = await _event(client, h, "単体 2")
    s2 = await _gacha(client, h, solo2, "単体B")
    src = await _event(client, h, "元")
    base, _, _ = await _setup(client, test_user_token, src)
    s3 = int(base.rsplit("/", 1)[1])
    await _make_solo(db_session, solo1)
    await _make_solo(db_session, solo2)
    dst = await _event(client, h, "先")
    await _gacha(client, h, dst, "既存")

    r = await _import(client, h, dst, (s1, "move"), (s3, "copy"), (s2, "move"))
    assert r.status_code == 200, r.text
    [m1, cp, m2] = r.json()["items"]
    # move は元の id のまま、copy は新しい id。並びは最後から続けて入る
    assert (m1["id"], m1["status"], m1["sort_order"]) == (s1, "draft", 1)
    assert (m2["id"], m2["status"], m2["sort_order"]) == (s2, "draft", 3)
    assert cp["id"] != s3 and (cp["name"], cp["status"], cp["sort_order"]) == ("通し", "draft", 2)
    assert await _names(client, h, dst) == ["既存", "単体A", "通し", "単体B"]


async def test_import_copy_keeps_source_and_lists_candidates(client, test_user_token):
    h = _h(test_user_token)
    src = await _event(client, h, "元")
    base, _, _ = await _setup(client, test_user_token, src)
    sid = int(base.rsplit("/", 1)[1])
    empty = await _gacha(client, h, src, "空")
    dst = await _event(client, h, "先")
    await _gacha(client, h, dst, "既存")

    items = (await client.get(f"/api/projects/{dst}/gacha-sets/import-sources", headers=h)).json()["items"]
    mine = [i for i in items if i["project_id"] == src]
    assert [(i["gacha_set_id"], i["mode"], i["project_name"]) for i in mine] == [(empty, "copy", "元"), (sid, "copy", "元")]
    assert all(i["project_id"] != dst for i in items)

    r = await _import(client, h, dst, (sid, "copy"), (empty, "copy"))
    assert r.status_code == 200, r.text
    j = r.json()
    assert [(s["name"], s["project_id"], s["status"], s["sort_order"]) for s in j["items"]] == [("通し", dst, "draft", 1), ("空", dst, "draft", 2)]
    assert j["items"][0]["id"] != sid and {p["name"] for p in j["items"][0]["prizes"]} == {"ふつう", "レア"}
    assert j["added_tag_names"] == ["N", "SSR"]
    # 元は残る
    s = (await client.get(f"{base}", headers=h)).json()
    assert (s["project_id"], s["status"]) == (src, "active")
    assert await _names(client, h, src) == ["通し", "空"]


# ---- 取り込み: 断る ----

async def test_import_rejects_and_changes_nothing(client, test_user_token, test_other_user_token, db_session):
    h, ho = _h(test_user_token), _h(test_other_user_token)
    solo = await _event(client, h, "単体")
    solo_sid = await _gacha(client, h, solo, "単体のガチャ")
    await _make_solo(db_session, solo)
    ev = await _event(client, h, "別")
    copy_sid = await _gacha(client, h, ev, "別のガチャ")
    theirs = await _event(client, ho, "他人")
    their_sid = await _gacha(client, ho, theirs, "他人のガチャ")
    dst = await _event(client, h, "先")

    # 他人のガチャは move・copy とも 404、他人のイベントへも 404
    assert (await _import(client, h, dst, (their_sid, "copy"))).status_code == 404
    assert (await _import(client, h, dst, (their_sid, "move"))).status_code == 404
    assert (await _import(client, h, theirs, (copy_sid, "copy"))).status_code == 404
    assert (await _import(client, ho, theirs, (solo_sid, "move"))).status_code == 404
    # 取り込み先が単体の置き場・存在しない → 404
    assert (await _import(client, h, solo, (copy_sid, "copy"))).status_code == 404
    assert (await _import(client, h, 999999, (copy_sid, "copy"))).status_code == 404
    # 単体でないガチャは移せない・同じイベントからは取り込めない・同じ物を 2 回 → 422
    assert (await _import(client, h, dst, (copy_sid, "move"))).status_code == 422
    assert (await _import(client, h, ev, (copy_sid, "copy"))).status_code == 422
    assert (await _import(client, h, dst, (copy_sid, "copy"), (copy_sid, "move"))).status_code == 422
    assert (await client.post(f"/api/projects/{dst}/gacha-sets/import", json={"items": []}, headers=h)).status_code == 422
    # 途中の 1 件が不正なら、前の物も取り込まない
    assert (await _import(client, h, dst, (copy_sid, "copy"), (solo_sid, "move"), (their_sid, "copy"))).status_code == 404
    assert (await _import(client, h, dst, (solo_sid, "move"), (copy_sid, "move"))).status_code == 422
    assert await _names(client, h, dst) == []
    assert await db_session.scalar(select(GachaSet.project_id).where(GachaSet.id == solo_sid)) == solo
    assert await db_session.scalar(select(func.count(GachaSet.id)).where(GachaSet.project_id == ev)) == 1
    # 単体の置き場に 2 個目がある時も移さない（ちょうど 1 個の時だけ）。2 個目は API では作れないので直接入れる
    await _gacha(client, h, ev, "2 個目")
    await db_session.execute(update(Project).where(Project.id == ev).values(is_solo=True))
    await db_session.commit()
    assert (await _import(client, h, dst, (copy_sid, "move"))).status_code == 422


# ---- 単体の置き場は一覧・公開に出さない ----

async def test_solo_event_is_hidden(client, test_user_token, test_project, db_session):
    h, pid = _h(test_user_token), test_project.id
    await _gacha(client, h, pid, "A")
    shown = await _event(client, h, "ふつう")
    my = (await client.get("/api/projects/user/my-projects", headers=h)).json()
    assert {p["id"] for p in my["projects"]} == {pid, shown}
    assert pid in [p["id"] for p in (await client.get("/api/projects")).json()["items"]]

    await db_session.execute(update(Project).where(Project.id == pid).values(watch_code="Solo356WatchCode000000", watch_on=True))
    await db_session.commit()
    assert (await client.get("/api/public/watch/Solo356WatchCode000000")).status_code == 200
    await _make_solo(db_session, pid)
    assert (await client.get("/api/public/watch/Solo356WatchCode000000")).status_code == 404
    my = (await client.get("/api/projects/user/my-projects", headers=h)).json()
    assert [p["id"] for p in my["projects"]] == [shown] and my["total"] == 1 and my["status_counts"]["active"] == 1
    paged = (await client.get("/api/projects/user/my-projects", params={"sort": "used", "page_size": 10}, headers=h)).json()
    assert [p["id"] for p in paged["projects"]] == [shown]
    assert pid not in [p["id"] for p in (await client.get("/api/projects")).json()["items"]]
    assert (await client.get(f"/api/public/projects/{pid}")).status_code == 404
    assert (await client.get(f"/api/public/projects/{pid}/history")).status_code == 404
    # 並べ替え・取り込みの先にもならない。一括移動の先にもならない
    assert (await client.get(f"/api/projects/{pid}/gacha-sets/import-sources", headers=h)).status_code == 404
    assert (await client.put(f"/api/projects/{pid}/gacha-sets/order", json={"ids": []}, headers=h)).status_code == 404
    s = await _gacha(client, h, shown, "移さない")
    r = await client.post(f"/api/projects/{shown}/gacha-sets/bulk", json={"ids": [s], "action": "move", "to_project_id": pid}, headers=h)
    assert r.status_code == 403


async def test_solo_event_keeps_exactly_one_gacha(client, test_user_token, db_session):
    """単体の置き場へは、作る・写す・端末から入れるのどれでも 2 個目を入れない。一括移動で外へも出さない（404）。"""
    h = _h(test_user_token)
    solo = await _event(client, h, "単体")
    sid = await _gacha(client, h, solo, "単体のガチャ")
    other = await _gacha(client, h, await _event(client, h, "別"), "別のガチャ")
    dst = await _event(client, h, "先")
    await _make_solo(db_session, solo)
    body = {"name": "2 個目", "draw_mode": "repeatable", "probability_mode": "weight"}
    assert (await client.post(f"/api/projects/{solo}/gacha-sets", json=body, headers=h)).status_code == 404
    assert (await client.post(f"/api/projects/{solo}/gacha-sets/{other}/copy", json={}, headers=h)).status_code == 404
    assert (await client.post(f"/api/projects/{solo}/gacha-sets/{sid}/copy", json={}, headers=h)).status_code == 404
    local = {"format": "gacha3-local", "version": 1, "listeners": [{"name": "みかん"}],
             "gachas": [{"name": "g", "draw_mode": "repeatable", "probability_mode": "weight", "pity_enabled": False,
                         "prizes": [{"file_id": 1, "name": "A", "weight": 1, "is_lose": False}]}]}
    assert (await client.post(f"/api/projects/{solo}/import/local", json=local, headers=h)).status_code == 404
    r = await client.post(f"/api/projects/{solo}/gacha-sets/bulk", json={"ids": [sid], "action": "move", "to_project_id": dst}, headers=h)
    assert r.status_code == 404
    assert (await db_session.scalars(select(GachaSet.id).where(GachaSet.project_id == solo))).all() == [sid]
    # 単体の置き場から外へ出すのは取り込みの move だけ
    assert (await _import(client, h, dst, (sid, "move"))).status_code == 200


async def test_import_move_when_same_member_is_already_in_destination(client, test_user_token, test_user, db_session):
    """同じメンバーが取り込み先にもいる時: 移したガチャの記録・天井・pt は単体のメンバーの行に付いたまま変わらず、
    取り込み先のメンバーの行もそのまま残る（どちらへまとめるかは #346 で決める）。"""
    h = _h(test_user_token)
    solo, sid, tj, _, _ = await _solo_with_records(client, test_user_token, db_session, test_user.id)
    dst = await _event(client, h, "先")
    mine = (await client.post(f"/api/projects/{dst}/targets", json={"name": "ほのか", "listener_id": tj["listener_id"]}, headers=h)).json()
    assert mine["listener_id"] == tj["listener_id"] and mine["id"] != tj["id"]
    before = await _snapshot(client, h, db_session, solo, sid, tj)

    assert (await _import(client, h, dst, (sid, "move"))).status_code == 200
    assert await _snapshot(client, h, db_session, dst, sid, tj) == before
    rows = (await db_session.execute(select(Target.id, Target.project_id).where(Target.listener_id == tj["listener_id"]))).all()
    assert sorted(rows) == sorted([(tj["id"], dst), (mine["id"], dst)])


async def test_import_and_order_lock_and_write_only_checked_rows(client, test_user_token, db_session):
    """PostgreSQL で流す SQL: 取り込みは自分のガチャの行だけを FOR UPDATE し、move は隠れたイベントの行も FOR UPDATE する。
    並べ替えは検証した id だけを書く。SQLite は FOR UPDATE を無視するので、PostgreSQL 向けに組み立てた文で確かめる。"""
    from sqlalchemy import event
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.orm import Session

    h = _h(test_user_token)
    solo = await _event(client, h, "単体")
    sid = await _gacha(client, h, solo, "単体のガチャ")
    await _make_solo(db_session, solo)
    dst = await _event(client, h, "先")
    a = await _gacha(client, h, dst, "A")

    sql = []
    grab = lambda state: sql.append(str(state.statement.compile(dialect=postgresql.dialect())))
    event.listen(Session, "do_orm_execute", grab)
    try:
        assert (await _import(client, h, dst, (sid, "move"))).status_code == 200
        assert (await client.put(f"/api/projects/{dst}/gacha-sets/order", json={"ids": [sid, a]}, headers=h)).status_code == 200
    finally:
        event.remove(Session, "do_orm_execute", grab)

    locks = [s for s in sql if "FOR UPDATE" in s]
    [sets_lock] = [s for s in locks if "FROM gacha_sets" in s]
    assert "projects.created_by =" in sets_lock and "gacha_sets.id IN" in sets_lock and "FOR UPDATE OF gacha_sets" in sets_lock
    assert any(s.startswith("SELECT projects.id \nFROM projects") for s in locks), locks
    [order] = [s for s in sql if s.startswith("UPDATE gacha_sets SET sort_order=CASE")]
    assert "gacha_sets.id IN" in order
