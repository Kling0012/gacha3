"""#391 配信予定: 予定の口・回の展開・次の公開の配信・migration。2026-12-07 は月曜。"""
from datetime import datetime
from pathlib import Path

import pytest
import sqlalchemy as sa

from app.models.schedule import StreamSchedule
from app.services import schedule as schedule_service


def H(token):
    return {"Authorization": f"Bearer {token}"}


def at(day, hhmm="00:00"):
    return datetime.fromisoformat(f"2026-12-{day:02d}T{hhmm}:00+09:00")


def once(date="2026-12-08", start="21:00", end="23:00", **kw):
    return {"title": "夜の配信", "kind": "once", "date": date, "start_time": start, "end_time": end, **kw}


def weekly(weekdays=(0,), **kw):
    return {"title": "毎週の配信", "kind": "weekly", "weekdays": list(weekdays), "starts_on": "2026-12-07",
            "start_time": "21:00", "end_time": "23:00", **kw}


async def add(client, token, body):
    r = await client.post("/api/schedules", json=body, headers=H(token))
    assert r.status_code == 201, r.text
    return r.json()


async def listed(client, token):
    return (await client.get("/api/schedules", headers=H(token))).json()["items"]


async def between(client, token, start, end):
    r = await client.get("/api/schedules/occurrences", params={"start": start.isoformat(), "end": end.isoformat()}, headers=H(token))
    assert r.status_code == 200, r.text
    return r.json()["items"]


async def public_between(db, user, start, end):
    return await schedule_service.occurrences(db, user.id, start, end, public_only=True)


async def test_create_returns_normalized_shape(client, test_user_token):
    made = await add(client, test_user_token, weekly([3, 1, 1], title="  朝の配信 "))
    assert {k: v for k, v in made.items() if k not in ("id", "created_at", "updated_at")} == {
        "title": "朝の配信", "kind": "weekly", "date": None, "weekdays": [1, 3], "starts_on": "2026-12-07", "ends_on": None,
        "start_time": "21:00", "end_time": "23:00", "timezone": "Asia/Tokyo", "skip_dates": [], "is_public": True}
    assert made["created_at"] and made["updated_at"]
    assert await listed(client, test_user_token) == [made]


async def test_once_drops_weekly_fields(client, test_user_token):
    made = await add(client, test_user_token, once(weekdays=[1], starts_on="2026-12-01", ends_on="2026-12-02"))
    assert (made["date"], made["weekdays"], made["starts_on"], made["ends_on"]) == ("2026-12-08", [], None, None)


async def test_login_required(client):
    assert (await client.get("/api/schedules")).status_code == 401


async def test_weekly_on_several_weekdays(client, test_user_token):
    made = await add(client, test_user_token, weekly([1, 3]))
    items = await between(client, test_user_token, at(7), at(18))
    assert [i["date"] for i in items] == ["2026-12-08", "2026-12-10", "2026-12-15", "2026-12-17"]
    assert items[0] == {"schedule_id": made["id"], "title": "毎週の配信", "kind": "weekly", "date": "2026-12-08",
                        "starts_at": "2026-12-08T21:00:00+09:00", "ends_at": "2026-12-08T23:00:00+09:00",
                        "is_public": True, "skipped": False}


async def test_skipped_day_is_marked_for_owner_and_hidden_from_public(client, db_session, test_user, test_user_token):
    await add(client, test_user_token, weekly(skip_dates=["2026-12-07"]))
    own = await between(client, test_user_token, at(7), at(15))
    assert [(i["date"], i["skipped"]) for i in own] == [("2026-12-07", True), ("2026-12-14", False)]
    assert [i["date"] for i in await public_between(db_session, test_user, at(7), at(15))] == ["2026-12-14"]


async def test_private_is_hidden_from_public_expansion(client, db_session, test_user, test_user_token):
    await add(client, test_user_token, once(is_public=False))
    assert [i["is_public"] for i in await between(client, test_user_token, at(8), at(9))] == [False]
    assert await public_between(db_session, test_user, at(8), at(9)) == []


async def test_overnight_occurrence_overlapping_period_is_included(client, test_user_token):
    await add(client, test_user_token, once("2026-12-09", "23:00", "01:00"))
    items = await between(client, test_user_token, at(10), at(11))
    assert [(i["date"], i["starts_at"], i["ends_at"]) for i in items] == [
        ("2026-12-09", "2026-12-09T23:00:00+09:00", "2026-12-10T01:00:00+09:00")]


async def test_occurrence_only_touching_period_is_excluded(client, test_user_token):
    await add(client, test_user_token, once("2026-12-09", "23:00", "01:00"))
    assert await between(client, test_user_token, at(10, "01:00"), at(11)) == []
    assert await between(client, test_user_token, at(9), at(9, "23:00")) == []


async def test_same_start_and_end_lasts_24_hours(client, test_user_token):
    await add(client, test_user_token, once("2026-12-09", "09:00", "09:00"))
    items = await between(client, test_user_token, at(9), at(11))
    assert [i["ends_at"] for i in items] == ["2026-12-10T09:00:00+09:00"]


async def test_weekly_stops_after_ends_on(client, test_user_token):
    await add(client, test_user_token, weekly(ends_on="2026-12-14"))
    assert [i["date"] for i in await between(client, test_user_token, at(7), at(31))] == ["2026-12-07", "2026-12-14"]


async def test_weekly_whose_only_day_is_ends_on_is_allowed(client, test_user_token):
    await add(client, test_user_token, weekly(starts_on="2026-12-08", ends_on="2026-12-14"))  # 開始から 7 日目の月曜だけ
    assert [i["date"] for i in await between(client, test_user_token, at(8), at(31))] == ["2026-12-14"]


async def test_times_are_computed_in_schedule_timezone(client, test_user_token):
    await add(client, test_user_token, once(timezone="America/New_York"))
    items = await between(client, test_user_token, at(9), at(10))  # ニューヨークの 8 日 21 時は日本の 9 日 11 時
    assert [(i["date"], i["starts_at"]) for i in items] == [("2026-12-08", "2026-12-08T21:00:00-05:00")]


async def test_next_stream_includes_live_one_across_midnight(client, db_session, test_user, test_user_token):
    await add(client, test_user_token, weekly(start_time="23:00", end_time="02:00"))
    got = await schedule_service.next_public_stream(db_session, test_user.id, at(8, "01:00"))
    assert got == {"title": "毎週の配信", "starts_at": at(7, "23:00"), "ends_at": at(8, "02:00")}


async def test_next_stream_moves_on_once_ended(client, db_session, test_user, test_user_token):
    await add(client, test_user_token, weekly())
    got = await schedule_service.next_public_stream(db_session, test_user.id, at(7, "23:00"))
    assert got["starts_at"] == at(14, "21:00")


async def test_next_stream_is_earliest_public_and_not_skipped(client, db_session, test_user, test_user_token):
    await add(client, test_user_token, once("2026-12-09", title="非公開", is_public=False))
    await add(client, test_user_token, weekly(skip_dates=["2026-12-14"]))
    await add(client, test_user_token, once("2026-12-16", title="特別な配信"))
    got = await schedule_service.next_public_stream(db_session, test_user.id, at(8))
    assert (got["title"], got["starts_at"]) == ("特別な配信", at(16, "21:00"))


@pytest.mark.parametrize("body", [once("2028-03-01"), weekly(starts_on="2028-01-03")])
async def test_next_stream_finds_far_future_start(client, db_session, test_user, test_user_token, body):
    await add(client, test_user_token, body)
    got = await schedule_service.next_public_stream(db_session, test_user.id, at(8))
    assert got["starts_at"].date().isoformat() == (body.get("date") or body["starts_on"])


async def test_next_stream_none_when_everything_ended(client, db_session, test_user, test_user_token):
    await add(client, test_user_token, once("2026-12-01"))
    await add(client, test_user_token, weekly(ends_on="2026-12-07"))
    assert await schedule_service.next_public_stream(db_session, test_user.id, at(8)) is None


async def test_others_schedule_is_404_and_invisible(client, test_user_token, test_other_user_token):
    theirs = await add(client, test_other_user_token, once())
    h, sid = H(test_user_token), theirs["id"]
    assert await listed(client, test_user_token) == []
    assert await between(client, test_user_token, at(8), at(9)) == []
    assert (await client.put(f"/api/schedules/{sid}", json=once("2026-12-09"), headers=h)).status_code == 404
    assert (await client.delete(f"/api/schedules/{sid}", headers=h)).status_code == 404
    assert (await client.post(f"/api/schedules/{sid}/skips", json={"date": "2026-12-08"}, headers=h)).status_code == 404
    assert (await client.delete(f"/api/schedules/{sid}/skips/2026-12-08", headers=h)).status_code == 404
    assert await listed(client, test_other_user_token) == [theirs]


@pytest.mark.parametrize("body", [
    weekly([]), weekly([7]), weekly(starts_on=None), weekly(ends_on="2026-12-06"),
    weekly(starts_on="2026-12-08", ends_on="2026-12-12"),  # 終了日までに選んだ月曜が無い（画面に一度も出ない予定になる）
    once(None),
    once("9999-12-31"), once(title="   "), once(title="あ" * 101), once(kind="daily"),
    once(start="9:00"), once(end="24:00"), once(start="21:00+09:00"), once(timezone="Mars/Olympus"), once(timezone=""),
])
async def test_bad_schedule_is_422_and_not_saved(client, test_user_token, body):
    r = await client.post("/api/schedules", json=body, headers=H(test_user_token))
    assert r.status_code == 422, r.text
    assert await listed(client, test_user_token) == []


@pytest.mark.parametrize("start,end", [
    ("2026-12-08T00:00:00", "2026-12-09T00:00:00"),              # 時差なし
    ("2026-12-09T00:00:00+09:00", "2026-12-09T00:00:00+09:00"),  # 開始と終了が同じ
    ("2026-12-09T00:00:00+09:00", "2026-12-08T00:00:00+09:00"),
    ("2026-12-01T00:00:00+09:00", "2027-02-01T00:00:01+09:00"),  # 62 日を超える
    ("0001-01-01T00:00:00+09:00", "0001-01-02T00:00:00+09:00"),  # 時差の計算であふれる
])
async def test_bad_period_is_422(client, test_user_token, start, end):
    r = await client.get("/api/schedules/occurrences", params={"start": start, "end": end}, headers=H(test_user_token))
    assert r.status_code == 422, r.text


async def test_period_of_62_days_is_allowed(client, test_user_token):
    start, end = datetime.fromisoformat("2026-12-01T00:00:00+09:00"), datetime.fromisoformat("2027-02-01T00:00:00+09:00")
    assert await between(client, test_user_token, start, end) == []


async def test_limit_of_100_schedules(client, db_session, test_user, test_user_token):
    db_session.add_all([StreamSchedule(user_id=test_user.id, title="配信", kind="once", date=at(8).date(),
                                       start_time=at(8).time(), end_time=at(8).time()) for _ in range(99)])
    await db_session.commit()
    await add(client, test_user_token, once())
    assert (await client.post("/api/schedules", json=once(), headers=H(test_user_token))).status_code == 422
    assert len(await listed(client, test_user_token)) == 100


async def test_put_replaces_and_keeps_skips_when_omitted(client, test_user_token):
    sid = (await add(client, test_user_token, weekly(skip_dates=["2026-12-14"])))["id"]
    r = await client.put(f"/api/schedules/{sid}", json=weekly([1, 2], title="変更後", is_public=False), headers=H(test_user_token))
    assert r.status_code == 200, r.text
    assert (r.json()["title"], r.json()["weekdays"], r.json()["is_public"], r.json()["skip_dates"]) == (
        "変更後", [1, 2], False, ["2026-12-14"])


async def test_put_replaces_skips_when_given(client, test_user_token):
    sid = (await add(client, test_user_token, weekly(skip_dates=["2026-12-14"])))["id"]
    r = await client.put(f"/api/schedules/{sid}", json=weekly(skip_dates=[]), headers=H(test_user_token))
    assert r.json()["skip_dates"] == []


async def test_add_and_remove_skip_days(client, test_user_token):
    h = H(test_user_token)
    sid = (await add(client, test_user_token, weekly()))["id"]
    for day in ("2026-12-21", "2026-12-14", "2026-12-21"):  # 順は問わず、同じ日は 1 つ
        r = await client.post(f"/api/schedules/{sid}/skips", json={"date": day}, headers=h)
        assert r.status_code == 200, r.text
    assert r.json()["skip_dates"] == ["2026-12-14", "2026-12-21"]
    for _ in range(2):  # 無い日を外しても何も起きない
        r = await client.delete(f"/api/schedules/{sid}/skips/2026-12-14", headers=h)
        assert r.status_code == 200 and r.json()["skip_dates"] == ["2026-12-21"]


async def test_delete(client, test_user_token):
    sid = (await add(client, test_user_token, once()))["id"]
    assert (await client.delete(f"/api/schedules/{sid}", headers=H(test_user_token))).status_code == 204
    assert await listed(client, test_user_token) == []


async def test_admin_can_delete_user_who_has_schedules(client, db_session, test_user, test_user_token, super_admin_token):
    await db_session.execute(sa.text("PRAGMA foreign_keys=ON"))
    await add(client, test_user_token, once())
    r = await client.delete(f"/api/auth/admin/users/{test_user.id}", headers=H(super_admin_token))
    assert r.status_code == 200, r.text
    assert await db_session.scalar(sa.select(sa.func.count()).select_from(StreamSchedule)) == 0


def test_migration_by_revision():
    """migration s3_schedule_001（revision ID で引く）: モデルと同じ表を足し、戻すと消える。"""
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory

    backend = Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))
    mig = ScriptDirectory.from_config(cfg).get_revision("s3_schedule_001").module
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE users (id INTEGER PRIMARY KEY)")
        c.exec_driver_sql("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)")
        c.exec_driver_sql("INSERT INTO alembic_version VALUES ('target_tallies_001')")
        c.exec_driver_sql("INSERT INTO users (id) VALUES (1)")
        with Operations.context(MigrationContext.configure(c)):
            mig.upgrade()
        insp = sa.inspect(c)
        assert "stream_schedules" in insp.get_table_names()
        assert {col["name"]: col["nullable"] for col in insp.get_columns("stream_schedules")} == {
            col.name: col.nullable for col in StreamSchedule.__table__.columns}
        assert [i["column_names"] for i in insp.get_indexes("stream_schedules")] == [["user_id"]]
        c.exec_driver_sql("INSERT INTO stream_schedules (user_id, title, kind, date, start_time, end_time) "
                          "VALUES (1, '配信', 'once', '2026-12-08', '21:00', '23:00')")
        row = c.exec_driver_sql("SELECT timezone, is_public, created_at, updated_at FROM stream_schedules").one()
        assert tuple(row[:2]) == ("Asia/Tokyo", 1) and row[2] and row[3]
    with eng.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            mig.downgrade()
        assert "stream_schedules" not in sa.inspect(c).get_table_names()
        assert c.exec_driver_sql("SELECT count(*) FROM users").scalar_one() == 1
