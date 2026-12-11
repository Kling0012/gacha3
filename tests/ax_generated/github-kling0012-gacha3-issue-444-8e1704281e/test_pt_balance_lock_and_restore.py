"""pt の残高をマイナスにしない（#444）。

1. 取り消した回を戻す時に残高が足りなければ 409 で断り、残高は 0 以上のままにする。
2. 消費（pt_balance.consume と listeners._apply）は残高を読む前に listeners の行を FOR UPDATE で固める。
"""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from app.models.gacha import GachaDraw, GachaDrawLog
from app.models.listener import ListenerPtEntry
from app.routers.listeners import PtEntryBody, _apply
from app.services import pt_balance
from tests.test_p0_integration import _setup


async def _person(client, h, name, pt):
    lid = (await client.post("/api/listeners", json={"name": name}, headers=h)).json()["id"]
    await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": pt}, headers=h)
    return lid


async def _bal(client, h, lid):
    return (await client.get(f"/api/listeners/{lid}", headers=h)).json()["pt_balance"]


async def _draw_300(client, h, base, tid, *, use_balance):
    body = {"target_id": tid, "count": 3}
    if use_balance:
        body["use_balance"] = True
    return (await client.post(f"{base}/roll", json=body, headers=h)).json()


async def _target(client, h, pid, name):
    return (await client.post(f"/api/projects/{pid}/targets", json={"name": name}, headers=h)).json()


# ---- 取り消しを戻す（残高が足りない） ----

async def test_restore_after_balance_spent_again_returns_409_and_keeps_balance(client, db_session, test_user_token, test_project):
    """300 → 300 使って 0 → 取り消して 300 → また 300 使って 0 → 最初の回を戻す: 409 で残高は 0 のまま。"""
    base, h, _ = await _setup(client, test_user_token, test_project.id, pt_per_roll=100, bundle=None)
    pid = test_project.id
    t = await _target(client, h, pid, "ゆき")
    lid = t["listener_id"]
    await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": 300}, headers=h)
    first = await _draw_300(client, h, base, t["id"], use_balance=True)
    assert first["balance_used"] == 300 and await _bal(client, h, lid) == 0
    assert (await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/void", headers=h)).status_code == 200
    assert await _bal(client, h, lid) == 300
    second = await _draw_300(client, h, base, t["id"], use_balance=True)
    assert second["balance_used"] == 300 and await _bal(client, h, lid) == 0

    r = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/restore", headers=h)

    assert r.status_code == 409
    await db_session.rollback()  # 失敗した要求の session は閉じられる（＝rollback）
    assert await _bal(client, h, lid) == 0


async def test_restore_with_enough_balance_returns_200_and_balance_stays_0(client, test_user_token, test_project):
    """残高が足りる時は今までどおり戻せる: 600 → 2 回分戻して 0（戻す機能を壊さない）。"""
    base, h, _ = await _setup(client, test_user_token, test_project.id, pt_per_roll=100, bundle=None)
    pid = test_project.id
    t = await _target(client, h, pid, "ゆき")
    lid = t["listener_id"]
    await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": 600}, headers=h)
    first = await _draw_300(client, h, base, t["id"], use_balance=True)
    assert await _bal(client, h, lid) == 300
    assert (await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/void", headers=h)).status_code == 200
    assert await _bal(client, h, lid) == 600
    second = await _draw_300(client, h, base, t["id"], use_balance=True)
    assert second["balance_used"] == 300 and await _bal(client, h, lid) == 300

    r = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/restore", headers=h)

    assert r.status_code == 200 and r.json()["voided"] is False
    assert await _bal(client, h, lid) == 0


async def test_restore_rejection_keeps_draw_voided_and_writes_no_log(client, db_session, test_user_token, test_project):
    """断られた時は取り消したまま（印が残る）で、戻す記録も残さない。"""
    base, h, _ = await _setup(client, test_user_token, test_project.id, pt_per_roll=100, bundle=None)
    pid = test_project.id
    t = await _target(client, h, pid, "ゆき")
    lid = t["listener_id"]
    await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": 300}, headers=h)
    first = await _draw_300(client, h, base, t["id"], use_balance=True)
    await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/void", headers=h)
    await _draw_300(client, h, base, t["id"], use_balance=True)

    r = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/restore", headers=h)
    await db_session.rollback()

    assert r.status_code == 409
    voided_at = await db_session.scalar(select(GachaDraw.voided_at).where(GachaDraw.id == first["draw_id"]))
    assert voided_at is not None
    actions = (await db_session.scalars(
        select(GachaDrawLog.action).where(GachaDrawLog.draw_id == first["draw_id"]))).all()
    assert "restore" not in actions


async def test_restore_draw_that_never_used_balance_is_allowed(client, test_user_token, test_project):
    """残高を使わないで引いた回は、残高がその回の pt より少なくても戻せる（取っていないので戻す物も無い）。"""
    base, h, _ = await _setup(client, test_user_token, test_project.id, pt_per_roll=100, bundle=None)
    pid = test_project.id
    t = await _target(client, h, pid, "ゆき")
    lid = t["listener_id"]
    await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": 100}, headers=h)
    r = await _draw_300(client, h, base, t["id"], use_balance=False)
    assert r["pt_spent"] == 300 and r["balance_used"] == 0 and await _bal(client, h, lid) == 100
    assert (await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/void", headers=h)).status_code == 200
    assert await _bal(client, h, lid) == 100

    restored = await client.post(f"/api/projects/{pid}/draws/d{r['draw_id']}/restore", headers=h)

    assert restored.status_code == 200 and restored.json()["voided"] is False
    assert await _bal(client, h, lid) == 100


# ---- 消費は残高を読む前に listeners の行を固める ----

class _RecordingSession:
    """本物の session に渡しながら、実行した statement を呼ばれた順に覚える。"""

    def __init__(self, session):
        self._session = session
        self.statements = []

    async def execute(self, statement, *args, **kwargs):
        self.statements.append(statement)
        return await self._session.execute(statement, *args, **kwargs)

    async def scalars(self, statement, *args, **kwargs):
        self.statements.append(statement)
        return await self._session.scalars(statement, *args, **kwargs)

    async def scalar(self, statement, *args, **kwargs):
        self.statements.append(statement)
        return await self._session.scalar(statement, *args, **kwargs)

    async def get(self, entity, ident, **kwargs):
        if kwargs.get("with_for_update"):
            self.statements.append(("get-for-update", ident))
        return await self._session.get(entity, ident, **kwargs)

    def __getattr__(self, name):
        return getattr(self._session, name)


def _compiled(statement):
    if isinstance(statement, tuple):
        return None
    try:
        return statement.compile(dialect=postgresql.dialect())
    except Exception:
        return None


def _sql(statement):
    c = _compiled(statement)
    return str(c) if c is not None else str(statement)


def _listener_locks(recorded, lid):
    """listeners の行を FOR UPDATE で取っている statement の位置。"""
    out = []
    for i, stmt in enumerate(recorded):
        if isinstance(stmt, tuple):
            if stmt[0] == "get-for-update" and stmt[1] == lid:
                out.append(i)
            continue
        sql = _sql(stmt)
        if "FOR UPDATE" not in sql.upper() or "listeners" not in sql.lower():
            continue
        params = getattr(_compiled(stmt), "params", None) or {}
        if lid in params.values():
            out.append(i)
    return out


def _first_balance_read(recorded):
    for i, stmt in enumerate(recorded):
        if not isinstance(stmt, tuple) and "listener_pt_entries" in _sql(stmt).lower():
            return i
    return None


async def test_pt_balance_consume_locks_listener_row_before_reading_balance(client, db_session, test_user_token, test_user):
    h = {"Authorization": f"Bearer {test_user_token}"}
    lid = await _person(client, h, "ゆき", 300)
    rec = _RecordingSession(db_session)

    entry, short = await pt_balance.consume(rec, lid, test_user.id, 100, at=datetime.now(timezone.utc), memo=None)

    assert short == 0 and entry is not None and entry.pt == -100
    locks, balance_read = _listener_locks(rec.statements, lid), _first_balance_read(rec.statements)
    assert locks, "listeners の行を FOR UPDATE で読んでいません"
    assert balance_read is not None
    assert min(locks) <= balance_read, "残高を読む前に listeners の行を固めていません"


async def test_listeners_apply_locks_listener_row_before_reading_balance(client, db_session, test_user_token, test_user):
    h = {"Authorization": f"Bearer {test_user_token}"}
    lid = await _person(client, h, "そら", 300)
    rec = _RecordingSession(db_session)
    e = ListenerPtEntry(listener_id=lid, owner_id=test_user.id)

    short = await _apply(rec, e, PtEntryBody(pt=-100))

    assert short == 0 and e.pt == -100
    locks, balance_read = _listener_locks(rec.statements, lid), _first_balance_read(rec.statements)
    assert locks, "listeners の行を FOR UPDATE で読んでいません"
    assert balance_read is not None
    assert min(locks) <= balance_read, "残高を読む前に listeners の行を固めていません"
