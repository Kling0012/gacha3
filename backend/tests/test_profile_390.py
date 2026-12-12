"""受け取りページの配信者欄（#390）。"""
import io
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from PIL import Image, ImageOps

from app.middleware.rate_limit import _fallback_store
from app.models.file import File
from app.models.user import User
from app.services.profile import render_icon


@pytest.fixture(autouse=True)
def _rate_limit_window():
    """Redis の無い試験では回数制限の記録がプロセスに残るので、次の試験ファイルに持ち越さない。"""
    _fallback_store.clear()
    yield
    _fallback_store.clear()


def H(t):
    return {"Authorization": f"Bearer {t}"}


async def _image(db, owner, tmp_path, name="icon.jpg", fmt="JPEG", size=(900, 600), mime="image/jpeg", data=None):
    path = tmp_path / name
    if data is None:
        ex = Image.Exif()
        ex[0x010F] = "CameraMaker"
        b = io.BytesIO()
        Image.new("RGB", size, (200, 10, 10)).save(b, fmt, exif=ex)
        data = b.getvalue()
    path.write_bytes(data)
    f = File(owner_id=owner.id, uploaded_by=owner.id, filename=name, original_name=name,
             file_path=str(path), file_size=len(data), mime_type=mime, file_type="file")
    db.add(f)
    await db.commit()
    return f


async def _put(client, token, **body):
    return await client.put("/api/me/profile", headers=H(token), json=body)


async def _info(client, target):
    return (await client.get(f"/api/download/{target.dl_token}/info")).json()


async def test_unset_info_is_unchanged(client, test_target):
    assert set(await _info(client, test_target)) == {
        "target_name", "project_name", "streamer_name", "is_archived", "file_count", "files", "ads", "theme"}


async def test_set_fields_appear_on_receive_page(client, test_user_token, test_target):
    r = await _put(client, test_user_token, handle=" @example ", bio="毎晩配信しています",
                   links=[{"url": "https://x.com/example"}, {"url": "https://youtu.be/example"}])
    assert r.status_code == 200
    assert (await _info(client, test_target))["profile"] == {
        "handle": "@example", "bio": "毎晩配信しています", "icon_url": None,
        "links": [{"url": "https://x.com/example"}, {"url": "https://youtu.be/example"}]}


async def test_get_returns_own_settings(client, test_user_token):
    empty = {"handle": None, "bio": None, "links": [], "icon_file_id": None, "show_next": False}
    assert (await client.get("/api/me/profile", headers=H(test_user_token))).json() == empty
    await _put(client, test_user_token, handle="example", links=[{"url": "https://example.com/a"}])
    got = (await client.get("/api/me/profile", headers=H(test_user_token))).json()
    assert got == {**empty, "handle": "example", "links": [{"url": "https://example.com/a"}]}


async def test_clearing_everything_hides_profile(client, test_user_token, test_target):
    await _put(client, test_user_token, handle="example")
    assert (await _put(client, test_user_token, handle="  ", bio="", links=[])).status_code == 200
    assert "profile" not in await _info(client, test_target)


async def test_show_next_alone_does_not_add_profile(client, test_user_token, test_target):
    """次の配信は s3a の next_public_stream が回を返す時だけ。予定が無ければ何も足さない"""
    assert (await _put(client, test_user_token, show_next=True)).json()["show_next"] is True
    assert "profile" not in await _info(client, test_target)


async def test_show_next_with_schedule_adds_next_stream(client, db_session, test_user, test_user_token, test_target):
    """ON で公開の回があれば、ほかの欄が空でも次の配信だけの profile を出す"""
    from app.models.schedule import StreamSchedule
    from datetime import date, time, timedelta
    when = date.today() + timedelta(days=1)  # 固定日にすると次日を過ぎた時に「終わった回」扱いになる
    db_session.add(StreamSchedule(user_id=test_user.id, title="夜の配信", kind="once",
                                  date=when, start_time=time(21, 0), end_time=time(23, 0)))
    await db_session.commit()
    assert (await _put(client, test_user_token, show_next=True)).status_code == 200
    p = (await _info(client, test_target))["profile"]
    assert p["next_stream"]["title"] == "夜の配信"
    assert p["next_stream"]["starts_at"].startswith(f"{when.isoformat()}T21:00")
    assert p["handle"] is None and p["bio"] is None and p["icon_url"] is None and p["links"] == []


async def test_show_next_off_and_private_and_past_hides_next_stream(client, db_session, test_user, test_user_token, test_target):
    """OFF・非公開の回・終わった回は出さない"""
    from app.models.schedule import StreamSchedule
    from datetime import date, time
    db_session.add(StreamSchedule(user_id=test_user.id, title="非公開", kind="once", is_public=False,
                                  date=date(2026, 12, 8), start_time=time(21, 0), end_time=time(23, 0)))
    db_session.add(StreamSchedule(user_id=test_user.id, title="終わった回", kind="once",
                                  date=date(2026, 12, 1), start_time=time(21, 0), end_time=time(23, 0)))
    await db_session.commit()
    await _put(client, test_user_token, show_next=False, handle="example")
    p = (await _info(client, test_target))["profile"]
    assert p["handle"] == "example"
    assert "next_stream" not in p
    await _put(client, test_user_token, show_next=True, handle="example")
    p = (await _info(client, test_target))["profile"]
    assert p["handle"] == "example"
    assert "next_stream" not in p


async def test_non_http_links_are_rejected(client, test_user_token):
    for url in ("javascript:alert(1)", "data:text/html,x", "ftp://example.com/", "//example.com/", "example.com", ""):
        r = await _put(client, test_user_token, links=[{"url": url}])
        assert r.status_code == 422, url


async def test_fourth_link_is_rejected(client, test_user_token):
    links = [{"url": f"https://example.com/{i}"} for i in range(4)]
    assert (await _put(client, test_user_token, links=links)).status_code == 422
    assert (await _put(client, test_user_token, links=links[:3])).status_code == 200


async def test_too_long_text_is_rejected(client, test_user_token):
    assert (await _put(client, test_user_token, handle="a" * 51)).status_code == 422
    assert (await _put(client, test_user_token, bio="あ" * 161)).status_code == 422
    assert (await _put(client, test_user_token, links=[{"url": "https://example.com/" + "a" * 500}])).status_code == 422


async def test_saved_links_can_be_saved_again(client, test_user_token):
    """保存の形（日本語は %XX に伸びる）で長さを数える。通った値は読み出してそのまま保存し直せる。"""
    assert (await _put(client, test_user_token, links=[{"url": "https://example.com/" + "あ" * 100}])).status_code == 422
    saved = (await _put(client, test_user_token, links=[{"url": "https://example.com/" + "あ" * 50}])).json()["links"]
    assert (await _put(client, test_user_token, links=saved)).status_code == 200


async def test_requires_login(client):
    assert (await client.put("/api/me/profile", json={"handle": "x"})).status_code == 401
    assert (await client.get("/api/me/profile")).status_code == 401


async def test_other_user_cannot_change_my_profile(client, test_user_token, test_other_user_token, test_user, test_target):
    await _put(client, test_user_token, handle="mine")
    assert (await _put(client, test_other_user_token, handle="theirs", user_id=test_user.id, id=test_user.id)).status_code == 200
    assert (await _info(client, test_target))["profile"]["handle"] == "mine"


async def test_other_users_file_cannot_be_icon(client, db_session, test_user_token, test_other_user, tmp_path):
    f = await _image(db_session, test_other_user, tmp_path)
    assert (await _put(client, test_user_token, icon_file_id=f.id)).status_code == 404


async def test_non_image_cannot_be_icon(client, db_session, test_user, test_user_token, tmp_path):
    fake = await _image(db_session, test_user, tmp_path, name="a.png", mime="image/png", data=b"<html>not an image</html>")
    svg = await _image(db_session, test_user, tmp_path, name="a.svg", mime="image/svg+xml",
                       data=b'<svg xmlns="http://www.w3.org/2000/svg"/>')
    text = File(owner_id=test_user.id, uploaded_by=test_user.id, filename="text_entry", original_name="t",
                file_path="", file_size=0, file_type="text", text_content="x")
    db_session.add(text)
    await db_session.commit()
    for f in (fake, svg, text):
        assert (await _put(client, test_user_token, icon_file_id=f.id)).status_code == 422, f.original_name


async def test_too_large_image_cannot_be_icon(client, db_session, test_user, test_user_token, tmp_path):
    f = await _image(db_session, test_user, tmp_path)
    f.file_size = 10 * 1024 * 1024 + 1
    await db_session.commit()
    assert (await _put(client, test_user_token, icon_file_id=f.id)).status_code == 422


async def test_too_many_pixels_says_so(client, db_session, test_user, test_user_token, tmp_path):
    """形式は合っている大きすぎる画像は、大きさが理由だと分かる文で断る。"""
    f = await _image(db_session, test_user, tmp_path, name="big.png", fmt="PNG", size=(7000, 7000), mime="image/png")
    r = await _put(client, test_user_token, icon_file_id=f.id)
    assert r.status_code == 422 and "大きすぎます" in r.json()["detail"], r.text


def test_icons_are_decoded_one_at_a_time(tmp_path, monkeypatch):
    """展開は 1 枚で数百 MB になり得るので、同時に開かれても 1 本ずつにする。"""
    running, peak = [], []
    real = ImageOps.exif_transpose

    def slow(im):
        running.append(1)
        peak.append(len(running))
        time.sleep(0.05)
        running.pop()
        return real(im)

    monkeypatch.setattr(ImageOps, "exif_transpose", slow)
    paths = []
    for i in range(4):
        p = tmp_path / f"{i}.png"
        Image.new("RGB", (8, 8)).save(p)
        paths.append(str(p))
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(render_icon, paths))
    assert max(peak) == 1


async def test_icon_is_served_small_and_without_exif(client, db_session, test_user, test_user_token, test_target, tmp_path):
    f = await _image(db_session, test_user, tmp_path)
    assert (await _put(client, test_user_token, icon_file_id=f.id)).status_code == 200
    url = (await _info(client, test_target))["profile"]["icon_url"]
    assert url == f"/api/download/{test_target.dl_token}/icon?v={f.id}"
    r = await client.get(url)
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp"
    im = Image.open(io.BytesIO(r.content))
    assert max(im.size) <= 256 and not im.getexif()


async def test_icon_404_when_not_set_or_link_invalid(client, db_session, test_user, test_user_token,
                                                     test_target, test_archived_target, tmp_path):
    assert (await client.get(f"/api/download/{test_target.dl_token}/icon")).status_code == 404
    f = await _image(db_session, test_user, tmp_path)
    await _put(client, test_user_token, icon_file_id=f.id)
    assert (await client.get(f"/api/download/{test_archived_target.dl_token}/icon")).status_code == 404
    assert (await client.get("/api/download/example-no-such-token/icon")).status_code == 404


async def test_archived_link_shows_no_profile(client, test_user_token, test_archived_target):
    await _put(client, test_user_token, handle="example")
    assert "profile" not in await _info(client, test_archived_target)


async def test_deleted_icon_file_drops_icon(client, db_session, test_user, test_user_token, test_target, tmp_path):
    f = await _image(db_session, test_user, tmp_path)
    await _put(client, test_user_token, icon_file_id=f.id)
    assert (await client.delete(f"/api/files/{f.id}", headers=H(test_user_token))).status_code == 204
    assert "profile" not in await _info(client, test_target)
    got = (await client.get("/api/me/profile", headers=H(test_user_token))).json()
    assert got["icon_file_id"] is None


def test_migration_adds_empty_columns_and_drops_them():
    """migration s3_profile_001（revision ID で引く）: 列を足すだけ。既存の行は空、次の配信は出さない。"""
    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))
    mig = ScriptDirectory.from_config(cfg).get_revision("s3_profile_001").module
    cols = {"profile_handle", "profile_icon_file_id", "profile_bio", "profile_links", "profile_show_next"}
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE files (id INTEGER PRIMARY KEY)")
        c.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT)")
        c.exec_driver_sql("INSERT INTO users (id, email) VALUES (1, 'a@example.com')")
        with Operations.context(MigrationContext.configure(c)):
            mig.upgrade()
        row = c.exec_driver_sql("SELECT email, profile_handle, profile_icon_file_id, profile_bio, profile_links, profile_show_next FROM users").one()
        assert tuple(row) == ("a@example.com", None, None, None, None, 0)
        fk, = sa.inspect(c).get_foreign_keys("users")
        assert (fk["referred_table"], fk["constrained_columns"]) == ("files", ["profile_icon_file_id"])
    with eng.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            mig.downgrade()
        assert not cols & {x["name"] for x in sa.inspect(c).get_columns("users")}
        assert c.exec_driver_sql("SELECT email FROM users").scalar() == "a@example.com"


async def test_admin_deleting_user_with_icon(client, db_session, test_user, test_user_token, super_admin_token, tmp_path):
    """アイコンを設定した人も管理者が消せる。本番と同じく外部キーを効かせる（ON DELETE SET NULL で外れる）"""
    await db_session.execute(sa.text("PRAGMA foreign_keys=ON"))
    f = await _image(db_session, test_user, tmp_path)
    await _put(client, test_user_token, icon_file_id=f.id)
    r = await client.delete(f"/api/auth/admin/users/{test_user.id}", headers=H(super_admin_token))
    assert r.status_code == 200, r.text
    assert await db_session.get(User, test_user.id) is None and await db_session.get(File, f.id) is None
