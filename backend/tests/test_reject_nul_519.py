"""URL に NUL 文字が入った要求は、DB に問い合わせる前に断る（#519、PostgreSQL では 500 になっていた）。"""
from unittest.mock import AsyncMock, patch

import pytest

from app.middleware.nul_char import BAD_CHAR, NOT_FOUND
from app.middleware.rate_limit import _fallback_store


@pytest.fixture(autouse=True)
def _clean_rate_limit():
    _fallback_store.clear()
    with patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        yield
    _fallback_store.clear()


@pytest.mark.parametrize("path", ["/api/dl/abc%00def", "/api/dl-all/abc%00def", "/api/download/test%00token/info", "/s/ab%00c"])
async def test_nul_in_path_is_404_before_db(client, path):
    with patch("app.services.target.get_target_dl_page_data", side_effect=AssertionError("DB に行った")):
        r = await client.get(path)
    assert r.status_code == 404
    assert r.json()["detail"] == NOT_FOUND


async def test_nul_in_query_is_400(client):
    r = await client.get("/api/auth/invite/validate?token=ab%00c")
    assert r.status_code == 400
    assert r.json()["detail"] == BAD_CHAR


async def test_normal_token_still_reaches_route(client, test_target):
    r = await client.get(f"/api/dl/{test_target.dl_token}")
    assert r.status_code == 200
