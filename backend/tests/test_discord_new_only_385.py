"""「新しく取った景品だけ送る」（#385）。Discord の API は差し替える。"""
import pathlib
from datetime import datetime, timezone

import pytest
import sqlalchemy as sa

from app.models.gacha import GachaRoll, GachaSet, GachaTargetTally
from app.services import gacha_engine
from tests.test_discord_bot import GUILD, _owner, bg_session, fake  # noqa: F401


@pytest.fixture
def pick(monkeypatch):
    """抽選で出る景品を名前の順番で決める。"""
    queue: list = []

    def many(candidates, probabilities, n):
        by_name = {p.name: p for p in candidates}
        return [by_name[queue.pop(0)] for _ in range(n)]

    monkeypatch.setattr(gacha_engine, "weighted_random_select_many", many)
    return queue


class Env:
    def __init__(self, client, h, pid, calls, sid, tid, ids):
        self.client, self.h, self.pid, self.calls, self.sid, self.tid, self.ids = client, h, pid, calls, sid, tid, ids
        self.base = f"/api/projects/{pid}/gacha-sets/{sid}"

    async def roll(self, queue, *names):
        queue.extend(names)
        r = await self.client.post(f"{self.base}/roll", json={"target_id": self.tid, "count": len(names)}, headers=self.h)
        assert r.status_code == 200, r.text
        return r.json()

    def sent(self, channel="51"):
        """51 は本人の個人チャンネル、52 はイベントの結果を流すチャンネル。"""
        return [c[2] for c in self.calls if c[1] == f"/channels/{channel}/messages"]


def lines(body):
    return body["embeds"][0]["description"].split("\n\n")[0].split("\n")


@pytest.fixture
def make(client, test_user_token, test_project, db_session, fake, bg_session):  # noqa: F811
    async def build(shared=None, **set_extra):
        calls, _ = fake
        h = {"Authorization": f"Bearer {test_user_token}"}
        pid = test_project.id
        (await _owner(db_session, test_project)).discord_guild_id = GUILD
        test_project.discord_send_guild_id = GUILD
        await db_session.commit()
        await client.put(f"/api/projects/{pid}/discord/feed", json={"channel_id": "52", "guild_id": GUILD}, headers=h)
        t = (await client.post(f"/api/projects/{pid}/targets", json={"name": "みるく", "discord": {"channel_id": "51"}}, headers=h)).json()
        r = await client.post(f"/api/projects/{pid}/gacha-sets", json={"name": "テスト", "draw_mode": "repeatable", **set_extra}, headers=h)
        assert r.status_code == 201, r.text
        base = f"/api/projects/{pid}/gacha-sets/{r.json()['id']}"
        ids = {}
        for name in ("A", "B", "C"):
            f = (await client.post(f"/api/projects/{pid}/files/text", json={"label": name, "content": name}, headers=h)).json()
            ids[name] = (await client.post(f"{base}/prizes", json={"name": name, "weight": 1, "file_id": f["id"]}, headers=h)).json()["id"]
        ids["ハズレ"] = (await client.post(f"{base}/prizes", json={"name": "ハズレ", "weight": 1, "is_lose": True}, headers=h)).json()["id"]
        if shared:  # (名前, 同じファイルを使う景品)
            fid = next(p["file_id"] for p in (await client.get(base, headers=h)).json()["prizes"] if p["name"] == shared[1])
            ids[shared[0]] = (await client.post(f"{base}/prizes", json={"name": shared[0], "weight": 1, "file_id": fid}, headers=h)).json()["id"]
        assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
        return Env(client, h, pid, calls, r.json()["id"], t["id"], ids)

    return build


async def test_personal_channel_gets_only_new_prizes(make, pick):
    e = await make(discord_new_only=True)
    await e.roll(pick, "A", "A", "ハズレ")
    first = e.sent()[-1]
    assert lines(first) == ["A ×2"]  # 同じ引きの新しい物は ×N で 1 行、ハズレは載せない
    assert first["embeds"][0]["title"] == "テスト 3連"  # 題は引いた数のまま
    await e.roll(pick, "A", "B")
    assert lines(e.sent()[-1]) == ["B"] and len(e.sent()) == 2


async def test_no_new_prize_sends_nothing_to_personal_channel(make, pick):
    e = await make(discord_new_only=True)
    await e.roll(pick, "A")
    await e.roll(pick, "A", "ハズレ")
    assert len(e.sent()) == 1 and len(e.sent("52")) == 2


async def test_feed_still_gets_everything(make, pick):
    e = await make(discord_new_only=True)
    await e.roll(pick, "A")
    await e.roll(pick, "A", "B", "ハズレ")
    assert lines(e.sent("52")[-1]) == ["A", "B", "ハズレ ×1"]


async def test_off_sends_everything_as_before(make, pick):
    e = await make()
    await e.roll(pick, "A")
    await e.roll(pick, "A", "ハズレ")
    assert lines(e.sent()[-1]) == ["A", "ハズレ ×1"] and len(e.sent()) == 2
    assert (await e.client.get(e.base, headers=e.h)).json()["discord_new_only"] is False


async def test_voided_draw_is_new_again_and_void_sends_nothing(make, pick):
    e = await make(discord_new_only=True)
    r = await e.roll(pick, "A")
    n = len(e.calls)
    assert (await e.client.post(f"/api/projects/{e.pid}/draws/d{r['draw_id']}/void", headers=e.h)).status_code == 200
    assert not any(c[1].endswith("/messages") for c in e.calls[n:])
    await e.roll(pick, "A")
    assert lines(e.sent()[-1]) == ["A"] and len(e.sent()) == 2


async def test_import_start_value_counts_as_owned(make, pick, db_session):
    e = await make(discord_new_only=True)
    db_session.add(GachaTargetTally(gacha_set_id=e.sid, target_id=e.tid, prizes={str(e.ids["A"]): 1}))
    await db_session.commit()
    await e.roll(pick, "A", "B")
    assert lines(e.sent()[-1]) == ["B"]


async def test_comp_sends_only_the_missing_prizes(make, pick):
    e = await make(discord_new_only=True, completion_pt=1000)
    await e.roll(pick, "A")
    r = await e.client.post(f"{e.base}/roll", json={"target_id": e.tid, "comp": True}, headers=e.h)
    assert r.status_code == 200, r.text
    assert sorted(lines(e.sent()[-1])) == ["B", "C"]
    assert sorted(lines(e.sent("52")[-1])) == ["A", "B", "C"]


async def test_switch_can_change_after_rolls_and_is_copied(make, pick, test_other_user_token):
    e = await make()
    await e.roll(pick, "A")
    other = {"Authorization": f"Bearer {test_other_user_token}"}
    assert (await e.client.patch(e.base, json={"discord_new_only": True}, headers=other)).status_code == 403
    r = await e.client.patch(e.base, json={"discord_new_only": True}, headers=e.h)
    assert r.status_code == 200 and r.json()["discord_new_only"] is True and r.json()["can_edit"] is False
    # 抽選済みで断る項目は今のまま断る
    assert (await e.client.patch(e.base, json={"discord_new_only": True, "draw_mode": "exhaustible_set"}, headers=e.h)).status_code == 400
    copy = await e.client.post(f"{e.base}/copy", json={"name": "写し"}, headers=e.h)
    assert copy.status_code == 201 and copy.json()["discord_new_only"] is True
    doc = (await e.client.get(f"/api/projects/{e.pid}/export", headers=e.h)).json()
    new = (await e.client.post("/api/projects/import", json={"document": doc}, headers=e.h)).json()
    sets = (await e.client.get(f"/api/projects/{new['project_id']}/gacha-sets", headers=e.h)).json()["items"]
    assert any(s["discord_new_only"] for s in sets)


def test_migration_s2_discord_msg_keeps_existing_rows_as_before():
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from alembic.script import ScriptDirectory

    backend = pathlib.Path(__file__).resolve().parents[1]
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))
    mig = ScriptDirectory.from_config(cfg).get_revision("s2_discord_msg_001").module
    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        for table in ("projects", "gacha_sets"):
            c.exec_driver_sql(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)")
            c.exec_driver_sql(f"INSERT INTO {table} (id) VALUES (1)")
        with Operations.context(MigrationContext.configure(c)):
            mig.upgrade()
        assert c.exec_driver_sql("SELECT discord_message_template FROM projects").scalar_one() is None
        assert not c.exec_driver_sql("SELECT discord_new_only FROM gacha_sets").scalar_one()
        with Operations.context(MigrationContext.configure(c)):
            mig.downgrade()
        assert [col["name"] for col in sa.inspect(c).get_columns("projects")] == ["id"]
        assert [col["name"] for col in sa.inspect(c).get_columns("gacha_sets")] == ["id"]


async def _resend(e, draw_id):
    return await e.client.post(f"/api/projects/{e.pid}/draws/d{draw_id}/resend", headers=e.h)


async def test_shared_file_already_owned_is_not_new(make, pick):
    e = await make(discord_new_only=True, shared=("A2", "A"))
    await e.roll(pick, "A")
    r = await e.roll(pick, "A2", "B")
    assert lines(e.sent()[-1]) == ["B"]
    assert (await _resend(e, r["draw_id"])).status_code == 200
    assert lines(e.sent()[-1]) == ["B"]


async def test_resend_sends_what_was_new_at_that_draw(make, pick):
    e = await make(discord_new_only=True)
    first = await e.roll(pick, "A", "A", "ハズレ")
    second = await e.roll(pick, "A", "B")
    third = await e.roll(pick, "B", "ハズレ")
    feed = len(e.sent("52"))
    for r, want in ((first, ["A ×2"]), (second, ["B"])):
        assert (await _resend(e, r["draw_id"])).status_code == 200
        assert lines(e.sent()[-1]) == want  # 後の引きに影響されない
    n = len(e.sent())
    assert (await _resend(e, third["draw_id"])).status_code == 409
    assert len(e.sent()) == n and len(e.sent("52")) == feed


async def test_resend_follows_void_and_import_start_value(make, pick, db_session):
    e = await make(discord_new_only=True)
    db_session.add(GachaTargetTally(gacha_set_id=e.sid, target_id=e.tid, prizes={str(e.ids["C"]): 1}))
    await db_session.commit()
    first = await e.roll(pick, "A")
    second = await e.roll(pick, "A", "B", "C")
    assert (await e.client.post(f"/api/projects/{e.pid}/draws/d{first['draw_id']}/void", headers=e.h)).status_code == 200
    assert (await _resend(e, second["draw_id"])).status_code == 200
    assert sorted(lines(e.sent()[-1])) == ["A", "B"]


async def test_resend_of_legacy_rows(make, pick, db_session):
    e = await make(discord_new_only=True)
    pid_a, pid_b = e.ids["A"], e.ids["B"]
    rows = [GachaRoll(gacha_set_id=e.sid, target_id=e.tid, gacha_prize_id=p, roll_number=k + 1,
                      rolled_at=datetime(2026, 1, k + 1, tzinfo=timezone.utc)) for k, p in enumerate((pid_a, pid_a, pid_b))]
    db_session.add_all(rows)
    await db_session.commit()
    ids = [r.id for r in rows]
    url = f"/api/projects/{e.pid}/draws/r{{}}/resend"
    assert (await e.client.post(url.format(ids[1]), headers=e.h)).status_code == 409
    assert (await e.client.post(url.format(ids[2]), headers=e.h)).status_code == 200
    assert lines(e.sent()[-1]) == ["B"]


async def test_resend_comp_and_off_setting(make, pick):
    e = await make(discord_new_only=True, completion_pt=1000, shared=("A2", "A"))
    await e.roll(pick, "B")
    r = await e.client.post(f"{e.base}/roll", json={"target_id": e.tid, "comp": True}, headers=e.h)
    live = sorted(lines(e.sent()[-1]))
    assert live == ["A", "A2", "C"]
    assert (await _resend(e, r.json()["draw_id"])).status_code == 200
    assert sorted(lines(e.sent()[-1])) == live
    assert (await e.client.patch(e.base, json={"discord_new_only": False}, headers=e.h)).status_code == 200
    assert (await _resend(e, r.json()["draw_id"])).status_code == 200
    assert sorted(lines(e.sent()[-1])) == ["A", "A2", "B", "C"]  # 切なら全部


async def test_pity_replacement_with_the_same_file_is_still_new(make, pick, db_session):
    """確定枠で初めての A を同じファイルの A2 に置き換えても、新しい物として送る。"""
    e = await make(discord_new_only=True, shared=("A2", "A"))
    gs = await db_session.get(GachaSet, e.sid)
    gs.pity_enabled = True
    gs.pity_rules = [{"type": "per_draw", "draw_count": 1, "minimum_count": 1, "prize_ids": [e.ids["A2"]]}]
    await db_session.commit()
    r = await e.roll(pick, "A")
    assert lines(e.sent()[-1]) == ["A2（天井）"]
    assert (await _resend(e, r["draw_id"])).status_code == 200
    assert lines(e.sent()[-1]) == ["A2（天井）"]
