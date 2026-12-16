"""pt の残高をマイナスにしない（issue 444）。

- 取り消した引きを戻す時、戻すと残高がマイナスになるなら 409 で断る。
- consume と手動の pt 記録は、残高を読む前に listeners の行を固める。
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from sqlalchemy import event, select
from sqlalchemy.dialects import postgresql

from app.models.gacha import GachaDraw, GachaDrawLog
from app.models.listener import ListenerPtEntry
from app.routers.listeners import PtEntryBody, _apply
from app.services import pt_balance
from app.services.listeners import add_listener


def _compiled(statement) -> str:
    try:
        return str(statement.compile(dialect=postgresql.dialect()))
    except Exception:
        return str(statement)


def _is_listener_lock(statement) -> bool:
    sql = _compiled(statement).upper()
    return "FOR UPDATE" in sql and re.search(r"\bFROM\s+LISTENERS\b", sql) is not None


def _is_balance_sum(statement) -> bool:
    sql = _compiled(statement).upper()
    return "SELECT" in sql and "LISTENER_PT_ENTRIES" in sql and "SUM(" in sql


def _record_statements(db_session) -> list:
    statements: list = []

    def _record(state) -> None:
        statements.append(state.statement)

    event.listen(db_session.sync_session, "do_orm_execute", _record)
    return statements


def _assert_lock_before_balance(statements: list) -> None:
    lock_indexes = [i for i, statement in enumerate(statements) if _is_listener_lock(statement)]
    balance_indexes = [i for i, statement in enumerate(statements) if _is_balance_sum(statement)]
    assert balance_indexes, "残高を数える SELECT が見つかりません"
    assert lock_indexes, "残高を読む前に listeners の行を固めていません"
    assert min(lock_indexes) < min(balance_indexes), "listeners の行ロックが残高の読み取りより後です"


async def _target(client, headers, pid, name):
    response = await client.post(f"/api/projects/{pid}/targets", json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def _add_pt(client, headers, lid, pt):
    response = await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": pt}, headers=headers)
    assert response.status_code == 201, response.text


async def _balance(client, headers, lid):
    response = await client.get(f"/api/listeners/{lid}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["pt_balance"]


async def _gacha(client, headers, pid, *, bundle=None):
    body = {"name": "残高の試験", "draw_mode": "repeatable", "probability_mode": "weight", "pt_per_roll": 100}
    if bundle is not None:
        body["bundles"] = [{"pt": bundle[1], "rolls": bundle[0]}]
    response = await client.post(f"/api/projects/{pid}/gacha-sets", json=body, headers=headers)
    assert response.status_code == 201, response.text
    base = f"/api/projects/{pid}/gacha-sets/{response.json()['id']}"
    text = (await client.post(
        f"/api/projects/{pid}/files/text", json={"label": "賞品", "content": "賞品"}, headers=headers)).json()
    response = await client.post(
        f"{base}/prizes", json={"name": "賞品", "weight": 1, "file_id": text["id"]}, headers=headers)
    assert response.status_code == 201, response.text
    assert (await client.post(f"{base}/activate", headers=headers)).status_code == 200
    return base


async def _roll(client, headers, base, target_id, count):
    response = await client.post(
        f"{base}/roll", json={"target_id": target_id, "count": count, "use_balance": True}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def _setup_300(client, headers, pid, *, bundle=None):
    target = await _target(client, headers, pid, "ゆき")
    lid = target["listener_id"]
    await _add_pt(client, headers, lid, 300)
    base = await _gacha(client, headers, pid, bundle=bundle)
    return target, lid, base


async def test_restore_rejects_when_balance_would_go_negative(client, test_user_token, test_project):
    """残高 300 → 300 引く → 取り消す → 300 引く → 最初の引きを戻す: 409 で残高は 0 のまま。"""
    headers = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    target, lid, base = await _setup_300(client, headers, pid)
    first = await _roll(client, headers, base, target["id"], 3)
    assert first["balance_used"] == 300
    assert await _balance(client, headers, lid) == 0
    response = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/void", headers=headers)
    assert response.status_code == 200, response.text
    assert await _balance(client, headers, lid) == 300
    await _roll(client, headers, base, target["id"], 3)
    assert await _balance(client, headers, lid) == 0
    response = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/restore", headers=headers)
    assert response.status_code == 409, response.text
    assert await _balance(client, headers, lid) == 0


async def test_restore_rejection_keeps_draw_voided(client, test_user_token, test_project, db_session):
    """戻すのを断った時、引きは取り消したままで戻す記録も残さない。"""
    headers = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    target, _lid, base = await _setup_300(client, headers, pid)
    first = await _roll(client, headers, base, target["id"], 3)
    await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/void", headers=headers)
    await _roll(client, headers, base, target["id"], 3)
    response = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/restore", headers=headers)
    assert response.status_code == 409, response.text
    db_session.expire_all()
    draw = await db_session.get(GachaDraw, first["draw_id"])
    assert draw is not None and draw.voided_at is not None
    restore_logs = (await db_session.scalars(
        select(GachaDrawLog).where(GachaDrawLog.draw_id == first["draw_id"], GachaDrawLog.action == "restore"))).all()
    assert restore_logs == []


async def test_restore_succeeds_when_balance_covers_used_pt(client, test_user_token, test_project):
    """残高が戻す分だけあれば 409 にせず戻り、残高は 0 になる。"""
    headers = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    target, lid, base = await _setup_300(client, headers, pid)
    first = await _roll(client, headers, base, target["id"], 3)
    await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/void", headers=headers)
    response = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/restore", headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["voided"] is False
    assert await _balance(client, headers, lid) == 0


async def test_restore_uses_balance_actually_spent_not_draw_price(client, test_user_token, test_project):
    """引きの値段より残高からの消費が少ない時は、使った分だけ戻せれば戻せる。"""
    headers = {"Authorization": f"Bearer {test_user_token}"}
    pid = test_project.id
    target, lid, base = await _setup_300(client, headers, pid, bundle=(11, 1000))
    first = await _roll(client, headers, base, target["id"], 12)
    assert first["pt_spent"] == 1100 and first["balance_used"] == 300
    assert await _balance(client, headers, lid) == 0
    response = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/void", headers=headers)
    assert response.status_code == 200, response.text
    assert await _balance(client, headers, lid) == 300
    response = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/restore", headers=headers)
    assert response.status_code == 200, response.text
    assert await _balance(client, headers, lid) == 0


async def test_consume_locks_listener_row_before_reading_balance(db_session, test_user):
    """consume は残高を読む前に listeners の行を FOR UPDATE で固める。"""
    listener = await add_listener(db_session, test_user.id, "ゆき")
    db_session.add(ListenerPtEntry(
        listener_id=listener.id, owner_id=test_user.id,
        occurred_at=datetime.now(timezone.utc), pt=300))
    await db_session.commit()
    statements = _record_statements(db_session)
    entry, short = await pt_balance.consume(
        db_session, listener.id, test_user.id, 300,
        at=datetime.now(timezone.utc), memo=None)
    assert entry is not None and entry.pt == -300 and short == 0
    _assert_lock_before_balance(statements)


async def test_apply_locks_listener_row_before_reading_balance(db_session, test_user):
    """手動のマイナスの記録も残高を読む前に listeners の行を FOR UPDATE で固める。"""
    listener = await add_listener(db_session, test_user.id, "ゆき")
    db_session.add(ListenerPtEntry(
        listener_id=listener.id, owner_id=test_user.id,
        occurred_at=datetime.now(timezone.utc), pt=100))
    await db_session.commit()
    entry = ListenerPtEntry(listener_id=listener.id, owner_id=test_user.id)
    statements = _record_statements(db_session)
    short = await _apply(db_session, entry, PtEntryBody(pt=-50))
    assert entry.pt == -50 and short == 0
    _assert_lock_before_balance(statements)
