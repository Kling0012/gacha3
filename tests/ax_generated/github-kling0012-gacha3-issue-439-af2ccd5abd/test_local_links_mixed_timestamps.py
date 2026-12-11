"""/api/local-links で、時刻の書き方（時差あり・時差なし・無し）が混ざっても 500 にならない（#439）。"""
from unittest.mock import AsyncMock, patch

import pytest
import sqlalchemy as sa
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.middleware.rate_limit import _fallback_store
from app.models.gacha import GachaDraw
from app.services import guest_links

DEV = "example-device4390000000000000001"
AWARE = "2026-12-08T10:00:00+09:00"  # 01:00 UTC
NAIVE = "2026-12-08T10:00:00"  # UTC として扱う


def _draw(local_id, at):
    return {"local_id": local_id, "at": at, "kind": "count", "pt_spent": 0,
            "results": [{"name": "スタンプ", "is_lose": False, "is_pity": False, "tag": None}]}


def _body(draws, device=DEV):
    return {"device_key": device, "gacha_name": "デジタル", "listener_name": "みるく", "guest": True, "draws": draws}


@pytest.fixture(autouse=True)
def _memory_limits():
    _fallback_store.clear()
    with patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        yield
    _fallback_store.clear()


@pytest.fixture
async def post(client):
    """ゲストで送る。500 は応答として受け取る（raise_app_exceptions=False）。"""
    async def _post(body):
        async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as c:
            return await c.post("/api/local-links", json=body)

    return _post


async def test_guest_mixed_aware_and_null_returns_200_and_adds_two(post):
    r = await post(_body([_draw("d1", AWARE), _draw("d2", None)]))
    assert r.status_code == 200, r.text
    assert r.json()["added"] == 2


async def test_guest_mixed_aware_and_naive_returns_200_and_adds_two(post):
    r = await post(_body([_draw("d1", AWARE), _draw("d2", NAIVE)]))
    assert r.status_code == 200, r.text
    assert r.json()["added"] == 2


async def test_aware_timestamp_is_saved_as_utc(post, db_session):
    assert (await post(_body([_draw("d1", AWARE)]))).status_code == 200
    draw = await db_session.scalar(sa.select(GachaDraw).where(GachaDraw.local_id == "d1"))
    assert guest_links.iso(draw.created_at) == "2026-12-08T01:00:00+00:00"


async def test_draws_are_sorted_by_utc_instant(post, db_session):
    r = await post(_body([_draw("later", "2026-12-08T02:00:00"), _draw("earlier", "2026-12-08T10:00:00+09:00")]))
    assert r.status_code == 200, r.text
    assert r.json()["added"] == 2
    rows = (await db_session.scalars(sa.select(GachaDraw).order_by(GachaDraw.id))).all()
    assert [(d.local_id, guest_links.iso(d.created_at)) for d in rows] == [
        ("earlier", "2026-12-08T01:00:00+00:00"),
        ("later", "2026-12-08T02:00:00+00:00"),
    ]
