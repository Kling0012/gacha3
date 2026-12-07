"""メンバーごとのファイル（#383）。ある人が景品で受け取るファイル＝その人の割当があれば割当、無ければ景品のファイル。
解決は services/prize_override の 1 か所で、受け取りページ・ZIP・1 件の認可・配信者の履歴が同じ答えになる。"""
import io
import json
import zipfile

from sqlalchemy import select

from app.models.file import File
from app.models.gacha import DrawMode, GachaPrize, GachaSet, GachaSetStatus, PrizeFileOverride
from app.models.project import Project, ProjectStatus
from app.models.target import Target
from app.services import prize_override, roll_store
from app.services.download import get_files_for_target
from app.services.target import get_target_prize_stats


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _file(db, owner, tmp_path, name, text=None):
    """実体のあるファイル（text を渡すとテキストの景品）。"""
    path = ""
    if text is None:
        p = tmp_path / name
        p.write_bytes(name.encode())
        path = str(p)
    f = File(owner_id=owner.id, filename=name, original_name=name, file_path=path,
             file_size=0 if text is not None else len(name.encode()), mime_type="text/plain" if text is not None else "image/png",
             uploaded_by=owner.id, file_type="text" if text is not None else "file", text_content=text)
    db.add(f)
    await db.flush()
    return f


async def _world(db, user, project, t1, t2, tmp_path):
    """景品 A（既定のファイル default.png）を 2 人とも当てたガチャ。special.png は割当に使うファイル。"""
    gs = GachaSet(project_id=project.id, name="割当", draw_mode=DrawMode.REPEATABLE.value, status=GachaSetStatus.ACTIVE.value)
    db.add(gs)
    await db.flush()
    default = await _file(db, user, tmp_path, "default.png")
    special = await _file(db, user, tmp_path, "special.png")
    a = GachaPrize(gacha_set_id=gs.id, file_id=default.id, name="A", weight=1)
    db.add(a)
    await db.flush()
    for t in (t1, t2):
        await roll_store.write_draw(db, gacha_set_id=gs.id, target_id=t.id, rolls=[{"gacha_prize_id": a.id, "roll_number": 1}])
    await db.commit()
    return gs, a, default, special


def _url(project, gs, prize, rest=""):
    return f"/api/projects/{project.id}/gacha-sets/{gs.id}/prizes/{prize.id}/overrides{rest}"


async def _override(client, token, project, gs, prize, target, f):
    r = await client.post(_url(project, gs, prize), json={"target_id": target.id, "file_id": f.id}, headers=_h(token))
    assert r.status_code == 200, r.text
    return r.json()


async def _dl_names(client, target):
    r = await client.get(f"/api/dl/{target.dl_token}")
    assert r.status_code == 200, r.text
    d = r.json()
    return sorted(x["original_name"] for x in d["files"] + d["text_entries"]), sorted(x["original_name"] for x in d["pending_entries"])


async def test_resolution_uses_override_only_for_that_member(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    await _override(client, test_user_token, test_project, gs, a, test_target, special)

    assert [f.id for f in await get_files_for_target(db_session, test_target.id)] == [special.id]
    assert [f.id for f in await get_files_for_target(db_session, test_target2.id)] == [default.id]


async def test_receive_page_shows_override_file(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    await _override(client, test_user_token, test_project, gs, a, test_target, special)

    assert (await _dl_names(client, test_target))[0] == ["special.png"]
    assert (await _dl_names(client, test_target2))[0] == ["default.png"]


async def test_zip_contains_override_file(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    await _override(client, test_user_token, test_project, gs, a, test_target, special)

    r = await client.get(f"/api/download/{test_target.dl_token}")
    assert r.status_code == 200
    assert zipfile.ZipFile(io.BytesIO(r.content)).namelist() == ["special.png"]


async def test_member_with_override_cannot_open_default_file(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    await _override(client, test_user_token, test_project, gs, a, test_target, special)

    r = await client.get(f"/api/download/{test_target.dl_token}/file/{default.id}")
    assert r.status_code == 404


async def test_member_with_override_opens_override_file(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    await _override(client, test_user_token, test_project, gs, a, test_target, special)

    r = await client.get(f"/api/download/{test_target.dl_token}/file/{special.id}")
    assert r.status_code == 200
    assert r.content == b"special.png"


async def test_other_member_cannot_open_override_file(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    await _override(client, test_user_token, test_project, gs, a, test_target, special)

    r = await client.get(f"/api/download/{test_target2.dl_token}/file/{special.id}")
    assert r.status_code == 404


async def test_override_with_other_users_file_is_404(client, db_session, test_user, test_user_token, test_other_user, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    theirs = await _file(db_session, test_other_user, tmp_path, "theirs.png")
    await db_session.commit()

    r = await client.post(_url(test_project, gs, a), json={"target_id": test_target.id, "file_id": theirs.id}, headers=_h(test_user_token))
    assert r.status_code == 404
    assert (await db_session.scalars(select(PrizeFileOverride))).all() == []


async def test_override_for_member_of_other_event_is_404(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    other_event = Project(name="別のイベント", created_by=test_user.id, status=ProjectStatus.ACTIVE.value)
    db_session.add(other_event)
    await db_session.flush()
    stranger = Target(project_id=other_event.id, name="別の人", dl_token="example-token-other-event")
    db_session.add(stranger)
    await db_session.commit()

    r = await client.post(_url(test_project, gs, a), json={"target_id": stranger.id, "file_id": special.id}, headers=_h(test_user_token))
    assert r.status_code == 404


async def test_override_on_other_users_event_is_refused(client, db_session, test_user, test_project, test_target, test_target2, test_other_user_token, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)

    r = await client.post(_url(test_project, gs, a), json={"target_id": test_target.id, "file_id": special.id}, headers=_h(test_other_user_token))
    assert r.status_code == 403
    assert (await client.get(_url(test_project, gs, a), headers=_h(test_other_user_token))).status_code == 403


async def test_override_on_lose_prize_is_400(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    lose = GachaPrize(gacha_set_id=gs.id, name="ハズレ", weight=1, is_lose=True)
    db_session.add(lose)
    await db_session.commit()

    r = await client.post(_url(test_project, gs, lose), json={"target_id": test_target.id, "file_id": special.id}, headers=_h(test_user_token))
    assert r.status_code == 400


async def test_override_can_be_set_after_rolls(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    # _world で 2 人とも引き済み。景品の編集は断られるが、割当は確率に効かないので設定できる
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    r = await client.patch(f"/api/projects/{test_project.id}/gacha-sets/{gs.id}/prizes/{a.id}", json={"weight": 5}, headers=_h(test_user_token))
    assert r.status_code == 400

    row = await _override(client, test_user_token, test_project, gs, a, test_target, special)
    assert (row["target_name"], row["file_name"], row["file_type"]) == ("Viewer1", "special.png", "file")


async def test_setting_again_replaces_the_file(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    other = await _file(db_session, test_user, tmp_path, "other.png")
    await db_session.commit()
    await _override(client, test_user_token, test_project, gs, a, test_target, special)
    await _override(client, test_user_token, test_project, gs, a, test_target, other)

    rows = (await client.get(_url(test_project, gs, a), headers=_h(test_user_token))).json()
    assert [(r["target_id"], r["file_name"]) for r in rows] == [(test_target.id, "other.png")]


async def test_removing_override_returns_default_file(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    row = await _override(client, test_user_token, test_project, gs, a, test_target, special)

    r = await client.delete(_url(test_project, gs, a, f"/{row['id']}"), headers=_h(test_user_token))
    assert r.status_code == 204
    assert (await _dl_names(client, test_target))[0] == ["default.png"]


async def test_adding_and_removing_override_keeps_receive_link(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    token = test_target.dl_token
    row = await _override(client, test_user_token, test_project, gs, a, test_target, special)
    assert (await _dl_names(client, test_target))[0] == ["special.png"]
    await client.delete(_url(test_project, gs, a, f"/{row['id']}"), headers=_h(test_user_token))

    await db_session.refresh(test_target)
    assert test_target.dl_token == token
    assert (await client.get(f"/api/dl/{token}")).status_code == 200


async def test_renaming_member_keeps_link_and_override(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    token = test_target.dl_token
    await _override(client, test_user_token, test_project, gs, a, test_target, special)

    r = await client.patch(f"/api/projects/{test_project.id}/targets/{test_target.id}", json={"name": "新しい名前"}, headers=_h(test_user_token))
    assert r.status_code == 200
    assert r.json()["dl_token"] == token
    assert (await _dl_names(client, test_target))[0] == ["special.png"]


async def test_placeholder_prize_is_received_only_by_member_with_override(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    voice = GachaPrize(gacha_set_id=gs.id, file_id=None, name="リクエストボイス", weight=1, is_placeholder=True)
    db_session.add(voice)
    await db_session.flush()
    letter = await _file(db_session, test_user, tmp_path, "お手紙", text="Viewer1 さんへ")
    for t in (test_target, test_target2):
        await roll_store.write_draw(db_session, gacha_set_id=gs.id, target_id=t.id, rolls=[{"gacha_prize_id": voice.id, "roll_number": 2}])
    await db_session.commit()
    await _override(client, test_user_token, test_project, gs, voice, test_target, letter)

    assert await _dl_names(client, test_target) == (["default.png", "お手紙"], [])
    assert await _dl_names(client, test_target2) == (["default.png"], ["リクエストボイス"])


async def test_deleting_override_file_returns_member_to_default(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    await _override(client, test_user_token, test_project, gs, a, test_target, special)

    r = await client.delete(f"/api/files/{special.id}", headers=_h(test_user_token))
    assert r.status_code == 204
    assert (await db_session.scalars(select(PrizeFileOverride))).all() == []
    assert (await _dl_names(client, test_target))[0] == ["default.png"]


async def test_streamer_history_shows_each_members_file(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    await _override(client, test_user_token, test_project, gs, a, test_target, special)

    r = await client.get(f"/api/projects/{test_project.id}/gacha-history", headers=_h(test_user_token))
    assert r.status_code == 200, r.text
    assert sorted((i["target_id"], i["file_id"]) for i in r.json()["items"]) == sorted(
        [(test_target.id, special.id), (test_target2.id, default.id)])
    summary = await client.get(f"/api/projects/{test_project.id}/targets/{test_target.id}/gacha-summary",
                               params={"gacha_set_id": gs.id}, headers=_h(test_user_token))
    assert summary.status_code == 200, summary.text
    s = summary.json()
    assert s["file_ids"] == [special.id]
    assert [r["file_id"] for r in s["rolls"]] == [special.id]


async def test_member_file_count_uses_override(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    await _override(client, test_user_token, test_project, gs, a, test_target, special)

    assert (await get_target_prize_stats(db_session, test_target.id))["file_ids"] == [special.id]
    many = await get_target_prize_stats(db_session, [test_target.id, test_target2.id], test_project.id)
    assert (many[test_target.id]["file_ids"], many[test_target2.id]["file_ids"]) == ([special.id], [default.id])


async def test_moving_gacha_to_other_event_drops_overrides(client, db_session, test_user, test_user_token, test_project, test_target, tmp_path):
    # 抽選前のガチャはメンバーを連れずに別のイベントへ移る。移す前のイベントのメンバーの割当は外す
    gs = GachaSet(project_id=test_project.id, name="移すガチャ", draw_mode=DrawMode.REPEATABLE.value, status=GachaSetStatus.DRAFT.value)
    db_session.add(gs)
    await db_session.flush()
    a = GachaPrize(gacha_set_id=gs.id, file_id=(await _file(db_session, test_user, tmp_path, "default.png")).id, name="A", weight=1)
    db_session.add(a)
    dest = Project(name="移す先", created_by=test_user.id, status=ProjectStatus.ACTIVE.value)
    db_session.add(dest)
    await db_session.commit()
    await _override(client, test_user_token, test_project, gs, a, test_target, await _file(db_session, test_user, tmp_path, "special.png"))

    r = await client.post(f"/api/projects/{test_project.id}/gacha-sets/bulk", json={"ids": [gs.id], "action": "move", "to_project_id": dest.id},
                          headers=_h(test_user_token))
    assert r.json()["processed"] == [gs.id]
    assert (await client.get(_url(dest, gs, a), headers=_h(test_user_token))).json() == []


async def _copy(client, token, project, gs):
    r = await client.post(f"/api/projects/{project.id}/gacha-sets/{gs.id}/copy", json={}, headers=_h(token))
    assert r.status_code == 201, r.text
    new = r.json()
    return new, next(p for p in new["prizes"] if p["name"] == "A")


async def test_copy_in_same_event_carries_overrides(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    # 同じイベントの複製はメンバーが同じなので、割当を新しい景品に付け替えて写す（決定 2026-12-08）
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    await _override(client, test_user_token, test_project, gs, a, test_target, special)

    new, new_a = await _copy(client, test_user_token, test_project, gs)

    rows = (await client.get(f"/api/projects/{test_project.id}/gacha-sets/{new['id']}/prizes/{new_a['id']}/overrides",
                             headers=_h(test_user_token))).json()
    assert [(o["target_id"], o["file_id"]) for o in rows] == [(test_target.id, special.id)]
    assert len((await client.get(_url(test_project, gs, a), headers=_h(test_user_token))).json()) == 1


async def test_copied_override_resolves_in_new_gacha(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    await _override(client, test_user_token, test_project, gs, a, test_target, special)
    new, new_a = await _copy(client, test_user_token, test_project, gs)
    for t in (test_target, test_target2):
        await roll_store.write_draw(db_session, gacha_set_id=new["id"], target_id=t.id, rolls=[{"gacha_prize_id": new_a["id"], "roll_number": 1}])
    await db_session.commit()

    resolved = await prize_override.file_ids_of(db_session, [(test_target.id, new_a["id"]), (test_target2.id, new_a["id"])])
    assert resolved.get((test_target.id, new_a["id"])) == special.id
    assert (test_target2.id, new_a["id"]) not in resolved


async def test_export_does_not_include_overrides(client, db_session, test_user, test_user_token, test_project, test_target, test_target2, tmp_path):
    # 書き出し・取り込みは別のイベントになりメンバーが別なので、割当を含めない（決定 2026-12-08）
    gs, a, default, special = await _world(db_session, test_user, test_project, test_target, test_target2, tmp_path)
    await _override(client, test_user_token, test_project, gs, a, test_target, special)

    doc = (await client.get(f"/api/projects/{test_project.id}/export?participants=true&records=true", headers=_h(test_user_token))).json()
    assert "override" not in json.dumps(doc)
    assert special.id not in {p["file_id"] for g in doc["gachas"] for p in g["prizes"]}


def test_migration_creates_and_drops_the_table():
    """リビジョン ID で引いて、表を作り・消せる（head に依存しない）。"""
    import sqlalchemy as sa
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory
    from pathlib import Path

    cfg = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).parents[1] / "alembic"))
    mod = ScriptDirectory.from_config(cfg).get_revision("s2_prize_override_001").module
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        for t in ("gacha_prizes", "targets", "files"):
            c.execute(sa.text(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY)"))
        with Operations.context(MigrationContext.configure(c)):
            mod.upgrade()
        cols = {x["name"] for x in sa.inspect(c).get_columns("prize_file_overrides")}
        assert cols == {"id", "gacha_prize_id", "target_id", "file_id", "created_at"}
        uniques = sa.inspect(c).get_unique_constraints("prize_file_overrides")
        assert [sorted(u["column_names"]) for u in uniques] == [["gacha_prize_id", "target_id"]]
        with Operations.context(MigrationContext.configure(c)):
            mod.downgrade()
        assert "prize_file_overrides" not in sa.inspect(c).get_table_names()
