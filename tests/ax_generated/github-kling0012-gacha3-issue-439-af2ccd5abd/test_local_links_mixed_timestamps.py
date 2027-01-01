"""端末の取り込み（/api/local-links）で、時刻の有無・時差が混ざっても 500 にしない（#439）。

受け入れの例: タイムゾーン付きの時刻と at が null の引きを、ゲスト（guest: true）で 1 回にまとめて送ると
200 で added == 2。並べる時はタイムゾーン無しを UTC として扱い、無い時刻は UTC の最小として先頭に置く。
"""
from unittest.mock import AsyncMock, patch

import pytest
import sqlalchemy as sa

from app.middleware.rate_limit import _fallback_store
from app.models.gacha import GachaDraw

DEVICE_KEY = "example-device-mixed-000000000001"


@pytest.fixture(autouse=True)
def _memory_limits():
    """外の Redis には触れず、回数の数え方だけを手元に置く（既存のゲスト試験と同じ）。"""
    _fallback_store.clear()
    with patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        yield
    _fallback_store.clear()


def _draw(local_id: str, at):
    return {"local_id": local_id, "at": at, "kind": "count", "pt_spent": 0,
            "results": [{"name": "スタンプ", "is_lose": False, "is_pity": False, "tag": None}]}


def _body(draws):
    return {"device_key": DEVICE_KEY, "gacha_name": "デジタル", "listener_name": "みるく", "guest": True, "draws": draws}


async def _first_rolls(db_session, local_ids):
    rows = (await db_session.execute(
        sa.select(GachaDraw.local_id, GachaDraw.first_roll).where(GachaDraw.local_id.in_(local_ids))
    )).all()
    return {local_id: first_roll for local_id, first_roll in rows}


async def test_guest_mixes_aware_and_null_timestamps_returns_200_and_adds_two(client):
    draws = [_draw("example-aware", "2026-12-08T10:00:00+09:00"), _draw("example-null", None)]

    response = await client.post("/api/local-links", json=_body(draws))

    assert response.status_code == 200, response.text
    assert response.json()["added"] == 2


async def test_guest_mixes_aware_and_naive_timestamps_returns_200_and_adds_two(client):
    draws = [_draw("example-aware", "2026-12-08T10:00:00+09:00"), _draw("example-naive", "2026-12-08T05:00:00")]

    response = await client.post("/api/local-links", json=_body(draws))

    assert response.status_code == 200, response.text
    assert response.json()["added"] == 2


async def test_naive_timestamp_is_treated_as_utc_when_ordering(client, db_session):
    """+09:00 の 10 時（UTC 1 時）は、時差の無い 5 時（UTC 5 時）より先に並ぶ。"""
    draws = [_draw("example-naive", "2026-12-08T05:00:00"), _draw("example-aware", "2026-12-08T10:00:00+09:00")]

    response = await client.post("/api/local-links", json=_body(draws))

    assert response.status_code == 200, response.text
    assert await _first_rolls(db_session, ["example-naive", "example-aware"]) == {
        "example-aware": 1,
        "example-naive": 2,
    }


async def test_null_timestamp_is_ordered_first(client, db_session):
    draws = [_draw("example-aware", "2026-12-08T10:00:00+09:00"), _draw("example-null", None)]

    response = await client.post("/api/local-links", json=_body(draws))

    assert response.status_code == 200, response.text
    assert await _first_rolls(db_session, ["example-null", "example-aware"]) == {
        "example-null": 1,
        "example-aware": 2,
    }
