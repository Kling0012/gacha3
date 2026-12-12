"""pt の残高がマイナスになる不具合（issue #444）の受け入れ試験。

- 取り消しを戻すとき、残高が足りなければ 409 で断り、残高を 0 以上に保つ。
- 消費（ガチャの pt_balance.consume と手入力の _apply）は、残高を読む前に
  listeners の行を FOR UPDATE で固める（PostgreSQL の同時引きの直列化）。
"""
from datetime import datetime, timezone

import pytest
from sqlalchemy import event

from app.services import pt_balance


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def _allow(*args, **kwargs):
        return None

    monkeypatch.setattr(rl, "check_rate_limit", _allow)


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


async def _gacha(client, h, pid, *, pt_per_roll=300):
    s = (
        await client.post(
            f"/api/projects/{pid}/gacha-sets",
            json={
                "name": "example-gacha",
                "draw_mode": "repeatable",
                "probability_mode": "weight",
                "pt_per_roll": pt_per_roll,
            },
            headers=h,
        )
    ).json()
    base = f"/api/projects/{pid}/gacha-sets/{s['id']}"
    f = (
        await client.post(
            f"/api/projects/{pid}/files/text",
            json={"label": "example-file", "content": "example"},
            headers=h,
        )
    ).json()
    prize = await client.post(
        f"{base}/prizes",
        json={"name": "example-prize", "weight": 1, "file_id": f["id"]},
        headers=h,
    )
    assert prize.status_code == 201, prize.text
    assert (await client.post(f"{base}/activate", headers=h)).status_code == 200
    return base


async def _target(client, h, pid, name="example-member"):
    t = (await client.post(f"/api/projects/{pid}/targets", json={"name": name}, headers=h)).json()
    assert t.get("listener_id"), t
    return t


async def _add_pt(client, h, lid, pt):
    r = await client.post(f"/api/listeners/{lid}/pt-entries", json={"pt": pt}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


async def _balance(client, h, lid):
    return (await client.get(f"/api/listeners/{lid}", headers=h)).json()["pt_balance"]


async def _roll(client, h, base, tid, *, count=1, use_balance=True):
    body = {"target_id": tid, "count": count}
    if use_balance:
        body["use_balance"] = True
    r = await client.post(f"{base}/roll", json=body, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


async def _draw_ref(client, h, pid, draw_id):
    return (await client.get(f"/api/projects/{pid}/draws/d{draw_id}", headers=h)).json()


def _sql(stmt):
    try:
        return str(stmt)
    except Exception:  # pragma: no cover - 念のため
        return ""


def _locks_listener_row(stmt):
    sql = _sql(stmt)
    if "listener_pt_entries" in sql.lower():
        return False
    if "listeners" not in sql.lower():
        return False
    if getattr(stmt, "_for_update_arg", None) is not None:
        return True
    return "FOR UPDATE" in sql.upper()


def _reads_balance(stmt):
    sql = _sql(stmt).lower()
    return "listener_pt_entries" in sql and "sum" in sql


def _capture_statements(db_session):
    captured = []

    def _capture(state):
        captured.append(state.statement)

    event.listen(db_session.sync_session, "do_orm_execute", _capture)
    return captured, lambda: event.remove(db_session.sync_session, "do_orm_execute", _capture)


def _assert_listener_locked_before_balance(captured):
    lock_at = [i for i, s in enumerate(captured) if _locks_listener_row(s)]
    balance_at = [i for i, s in enumerate(captured) if _reads_balance(s)]
    assert balance_at, "残高の読み取りが実行されていない"
    assert lock_at, "残高を読む前に listeners の行を FOR UPDATE で固めていない"
    assert min(lock_at) <= min(balance_at), "listeners の行を固める前に残高を読んでいる"


async def test_restore_with_insufficient_balance_returns_409(client, test_user_token, test_project):
    h = _headers(test_user_token)
    pid = test_project.id
    base = await _gacha(client, h, pid)
    t = await _target(client, h, pid)
    await _add_pt(client, h, t["listener_id"], 300)

    first = await _roll(client, h, base, t["id"])
    assert first["pt_spent"] == 300
    assert await _balance(client, h, t["listener_id"]) == 0
    assert (await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/void", headers=h)).status_code == 200
    assert await _balance(client, h, t["listener_id"]) == 300

    second = await _roll(client, h, base, t["id"])
    assert second["pt_spent"] == 300
    assert await _balance(client, h, t["listener_id"]) == 0

    r = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/restore", headers=h)
    assert r.status_code == 409
    assert await _balance(client, h, t["listener_id"]) == 0


async def test_restore_with_insufficient_balance_keeps_draw_voided(client, test_user_token, test_project):
    h = _headers(test_user_token)
    pid = test_project.id
    base = await _gacha(client, h, pid)
    t = await _target(client, h, pid)
    await _add_pt(client, h, t["listener_id"], 300)

    first = await _roll(client, h, base, t["id"])
    await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/void", headers=h)
    await _roll(client, h, base, t["id"])

    r = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/restore", headers=h)
    assert r.status_code == 409
    draw = await _draw_ref(client, h, pid, first["draw_id"])
    assert draw["voided"] is True
    assert [log["action"] for log in draw["logs"]] == ["void"]


async def test_restore_with_extra_balance_succeeds(client, test_user_token, test_project):
    h = _headers(test_user_token)
    pid = test_project.id
    base = await _gacha(client, h, pid)
    t = await _target(client, h, pid)
    await _add_pt(client, h, t["listener_id"], 900)

    first = await _roll(client, h, base, t["id"])
    assert await _balance(client, h, t["listener_id"]) == 600
    await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/void", headers=h)
    assert await _balance(client, h, t["listener_id"]) == 900
    await _roll(client, h, base, t["id"])
    assert await _balance(client, h, t["listener_id"]) == 600

    r = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/restore", headers=h)
    assert r.status_code == 200
    assert await _balance(client, h, t["listener_id"]) == 300


async def test_restore_at_exact_balance_succeeds(client, test_user_token, test_project):
    h = _headers(test_user_token)
    pid = test_project.id
    base = await _gacha(client, h, pid)
    t = await _target(client, h, pid)
    await _add_pt(client, h, t["listener_id"], 600)

    first = await _roll(client, h, base, t["id"])
    await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/void", headers=h)
    await _roll(client, h, base, t["id"])
    assert await _balance(client, h, t["listener_id"]) == 300

    r = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/restore", headers=h)
    assert r.status_code == 200
    assert await _balance(client, h, t["listener_id"]) == 0


async def test_restore_uses_actual_consumed_amount_not_draw_price(client, test_user_token, test_project):
    h = _headers(test_user_token)
    pid = test_project.id
    base = await _gacha(client, h, pid)
    t = await _target(client, h, pid)
    await _add_pt(client, h, t["listener_id"], 500)

    first = await _roll(client, h, base, t["id"], count=4)
    assert first["pt_spent"] == 1200
    assert first["balance_used"] == 500
    assert await _balance(client, h, t["listener_id"]) == 0
    await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/void", headers=h)
    assert await _balance(client, h, t["listener_id"]) == 500

    r = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/restore", headers=h)
    assert r.status_code == 200
    assert await _balance(client, h, t["listener_id"]) == 0


async def test_restore_draw_without_balance_consumption_succeeds(client, test_user_token, test_project):
    h = _headers(test_user_token)
    pid = test_project.id
    base = await _gacha(client, h, pid)
    t = await _target(client, h, pid)

    first = await _roll(client, h, base, t["id"], use_balance=False)
    assert first["balance_used"] == 0
    assert await _balance(client, h, t["listener_id"]) == 0
    await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/void", headers=h)
    assert await _balance(client, h, t["listener_id"]) == 0

    r = await client.post(f"/api/projects/{pid}/draws/d{first['draw_id']}/restore", headers=h)
    assert r.status_code == 200
    assert await _balance(client, h, t["listener_id"]) == 0


async def test_consume_never_makes_balance_negative(client, test_user_token, test_project, db_session):
    h = _headers(test_user_token)
    pid = test_project.id
    t = await _target(client, h, pid)
    await _add_pt(client, h, t["listener_id"], 300)

    entry, short = await pt_balance.consume(
        db_session,
        t["listener_id"],
        test_project.created_by,
        500,
        at=datetime.now(timezone.utc),
        memo="example-memo",
    )
    assert entry is not None
    assert entry.pt == -300
    assert short == 200
    assert await _balance(client, h, t["listener_id"]) == 0


async def test_consume_locks_listener_row_before_reading_balance(
    client, test_user_token, test_project, db_session
):
    h = _headers(test_user_token)
    pid = test_project.id
    t = await _target(client, h, pid)
    await _add_pt(client, h, t["listener_id"], 300)

    captured, stop = _capture_statements(db_session)
    try:
        entry, short = await pt_balance.consume(
            db_session,
            t["listener_id"],
            test_project.created_by,
            100,
            at=datetime.now(timezone.utc),
            memo="example-memo",
        )
    finally:
        stop()

    assert entry is not None and entry.pt == -100 and short == 0
    _assert_listener_locked_before_balance(captured)


async def test_negative_pt_entry_locks_listener_row_before_reading_balance(
    client, test_user_token, db_session
):
    h = _headers(test_user_token)
    lid = (await client.post("/api/listeners", json={"name": "example-member"}, headers=h)).json()["id"]
    await _add_pt(client, h, lid, 300)

    captured, stop = _capture_statements(db_session)
    try:
        r = await client.post(
            f"/api/listeners/{lid}/pt-entries", json={"pt": -100, "memo": "example-memo"}, headers=h
        )
    finally:
        stop()

    assert r.status_code in (200, 201)
    assert r.json()["pt"] == -100
    _assert_listener_locked_before_balance(captured)
