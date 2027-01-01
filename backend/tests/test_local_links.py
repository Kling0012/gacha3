"""端末で引いた結果から受け取りリンク（#107）。"""
from unittest.mock import AsyncMock, patch

import sqlalchemy as sa

from app.config import settings
from app.middleware.rate_limit import _fallback_store
from app.models.file import File
from app.models.gacha import GachaDraw, GachaDrawItem, GachaPrize
from app.models.prize_tag import PrizeTag

GOOD = "dev-abcdefgh1234"


def _draw(lid, names, pt=0, at="2026-11-21T10:00:00+09:00"):
    return {"local_id": lid, "at": at, "kind": "pt" if pt else "count", "pt_spent": pt,
            "results": [{"name": n, "is_lose": n == "ハズレ", "is_pity": n.endswith("!"), "tag": None if n == "ハズレ" else {"name": "SSR" if "ボイス" in n else "N", "color": "#d97706", "sort_order": 3 if "ボイス" in n else 0}} for n in names]}


async def test_publish_is_idempotent_and_appends(client, test_user_token, test_other_user_token):
    h = {"Authorization": f"Bearer {test_user_token}"}
    body = {"device_key": GOOD, "gacha_name": "デジタル", "listener_name": "みるく", "draws": [_draw("d1", ["スタンプ", "ボイス", "ハズレ"], 300)]}
    r1 = (await client.post("/api/local-links", json=body, headers=h)).json()
    assert r1["added"] == 1 and r1["dl_url"].startswith("/dl/")
    r2 = (await client.post("/api/local-links", json=body, headers=h)).json()
    assert r2["added"] == 0 and r2["dl_url"] == r1["dl_url"] and r2["project_id"] == r1["project_id"]
    body["draws"].append(_draw("d2", ["スタンプ"], at="2026-11-21T10:05:00+09:00"))
    r3 = (await client.post("/api/local-links", json=body, headers=h)).json()
    assert r3["added"] == 1 and r3["dl_url"] == r1["dl_url"]
    tok = r1["dl_url"].split("/dl/")[1]
    page = (await client.get(f"/api/dl/{tok}")).json()
    rows = page["files"] + page["text_entries"]
    assert sorted({x["original_name"] for x in rows}) == ["スタンプ", "ボイス"]
    assert {x["original_name"]: (x["tag_name"], x.get("tag_color")) for x in rows}["ボイス"] == ("SSR", "#d97706")
    hist = (await client.get(f"/api/projects/{r1['project_id']}/gacha-history", headers=h)).json()
    assert hist["total"] == 4
    # 別のリスナーは別のリンク、同じイベント
    r4 = (await client.post("/api/local-links", json={**body, "listener_name": "あお", "draws": [_draw("d9", ["スタンプ"])]}, headers=h)).json()
    assert r4["project_id"] == r1["project_id"] and r4["dl_url"] != r1["dl_url"]
    # 別の人の同じ端末キーは別のイベント
    o = (await client.post("/api/local-links", json=body, headers={"Authorization": f"Bearer {test_other_user_token}"})).json()
    assert o["project_id"] != r1["project_id"]


async def test_requires_login_and_valid_key(client, test_user_token):
    body = {"device_key": GOOD, "gacha_name": "g", "listener_name": "l", "draws": []}
    assert (await client.post("/api/local-links", json=body)).status_code == 401
    bad = {**body, "device_key": "../x"}
    assert (await client.post("/api/local-links", json=bad, headers={"Authorization": f"Bearer {test_user_token}"})).status_code == 422


def _inert_results(count: int):
    return [
        {
            "name": f"inert-item-{i:04d}",
            "is_lose": False,
            "is_pity": False,
            "tag": {"name": f"inert-tag-{i:04d}", "color": "#111111", "sort_order": 0},
        }
        for i in range(count)
    ]


async def test_oversized_draw_results_rejected_422_without_writes(client, db_session):
    payload = {
        "device_key": "inertdevicekey001",
        "gacha_name": "inert-gacha",
        "listener_name": "inert-listener",
        "guest": True,
        "draws": [{"local_id": "inert-draw-1", "kind": "count", "pt_spent": 0, "results": _inert_results(2500)}],
    }
    resp = await client.post("/api/local-links", json=payload)
    assert resp.status_code == 422
    for model in (PrizeTag, File, GachaPrize, GachaDraw, GachaDrawItem):
        assert await db_session.scalar(sa.select(sa.func.count()).select_from(model)) == 0


async def test_excessive_total_results_across_draws_rejected_422(client, test_user_token):
    draws = [
        {"local_id": f"draw-{i}", "kind": "count", "pt_spent": 0, "results": _inert_results(1000)}
        for i in range(11)
    ]
    payload = {
        "device_key": GOOD,
        "gacha_name": "inert-gacha",
        "listener_name": "inert-listener",
        "draws": draws,
    }
    resp = await client.post("/api/local-links", json=payload, headers={"Authorization": f"Bearer {test_user_token}"})
    assert resp.status_code == 422


async def test_guest_over_quota_rejected_before_any_insert(client, test_engine, monkeypatch):
    _fallback_store.clear()
    monkeypatch.setattr(settings, "GUEST_DEVICE_BYTES", 2000)
    inserts = []

    def _capture_inserts(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("INSERT"):
            inserts.append(statement)

    payload = {
        "device_key": "inertdevicekey002",
        "gacha_name": "inert-gacha",
        "listener_name": "inert-listener",
        "guest": True,
        "draws": [{"local_id": "inert-draw-1", "kind": "count", "pt_spent": 0, "results": _inert_results(50)}],
    }
    sa.event.listen(test_engine.sync_engine, "before_cursor_execute", _capture_inserts)
    try:
        with patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
            resp = await client.post("/api/local-links", json=payload)
    finally:
        sa.event.remove(test_engine.sync_engine, "before_cursor_execute", _capture_inserts)
        _fallback_store.clear()

    assert resp.status_code == 413
    assert inserts == []


async def test_guest_over_site_quota_rejected_before_any_insert(client, test_engine, monkeypatch):
    _fallback_store.clear()
    monkeypatch.setattr(settings, "GUEST_SITE_BYTES", 1)
    inserts = []

    def _capture_inserts(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("INSERT"):
            inserts.append(statement)

    payload = {
        "device_key": "inertdevicekey003",
        "gacha_name": "inert-gacha",
        "listener_name": "inert-listener",
        "guest": True,
        "draws": [{"local_id": "inert-draw-1", "kind": "count", "pt_spent": 0, "results": _inert_results(5)}],
    }
    sa.event.listen(test_engine.sync_engine, "before_cursor_execute", _capture_inserts)
    try:
        with patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
            resp = await client.post("/api/local-links", json=payload)
    finally:
        sa.event.remove(test_engine.sync_engine, "before_cursor_execute", _capture_inserts)
        _fallback_store.clear()

    assert resp.status_code == 503
    assert inserts == []


async def test_guest_idempotent_retry_near_quota_succeeds_while_new_draw_rejected_without_inserts(
    client, db_session, test_engine, monkeypatch
):
    _fallback_store.clear()
    payload = {
        "device_key": "inertdevicekey004",
        "gacha_name": "inert-gacha",
        "listener_name": "inert-listener",
        "guest": True,
        "draws": [_draw("d1", ["スタンプ", "ハズレ"])],
    }
    with patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        r1 = await client.post("/api/local-links", json=payload)
        assert r1.status_code == 200 and r1.json()["added"] == 1

        from app.models.target import Target
        target = await db_session.get(Target, r1.json()["target_id"])
        # Cap quota to the exact bytes currently used: retry should pass, new draw should 413 with 0 INSERTs
        monkeypatch.setattr(settings, "GUEST_DEVICE_BYTES", int(target.guest_bytes))

        r_retry = await client.post("/api/local-links", json=payload)
        assert r_retry.status_code == 200 and r_retry.json()["added"] == 0

        inserts = []

        def _capture_inserts(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("INSERT"):
                inserts.append(statement)

        sa.event.listen(test_engine.sync_engine, "before_cursor_execute", _capture_inserts)
        try:
            r_new = await client.post(
                "/api/local-links",
                json={**payload, "draws": [_draw("d1", ["スタンプ", "ハズレ"]), _draw("d2", ["新しい景品"])]},
            )
        finally:
            sa.event.remove(test_engine.sync_engine, "before_cursor_execute", _capture_inserts)

    _fallback_store.clear()
    assert r_new.status_code == 413
    assert inserts == []

