"""回数制限の接続元の判定（#420）: TRUSTED_PROXY_IPS は CIDR を解し、X-Forwarded-For は右から読んで最初の未信頼の番地を使う。"""
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from starlette.requests import Request

from app.config import settings
from app.middleware.rate_limit import _fallback_store, _get_client_ip


def _req(direct, xff=None, real_ip=None):
    headers = []
    if xff is not None:
        headers.append((b"x-forwarded-for", xff.encode()))
    if real_ip is not None:
        headers.append((b"x-real-ip", real_ip.encode()))
    return Request({"type": "http", "method": "POST", "path": "/x", "headers": headers, "client": (direct, 1)})


def _ip(trusted, *args, **kwargs):
    with patch.object(settings, "TRUSTED_PROXY_IPS", trusted):
        return _get_client_ip(_req(*args, **kwargs))


def test_rightmost_untrusted_hop_is_used():
    assert _ip("10.0.0.2", "10.0.0.2", xff="198.51.100.7, 203.0.113.9") == "203.0.113.9"


async def test_spoofed_xff_does_not_bypass_login_limit(client: AsyncClient):
    _fallback_store.clear()
    body = {"email": "w3a-nobody@example.com", "password": "example-wrong"}
    with patch.object(settings, "TRUSTED_PROXY_IPS", "127.0.0.1"), \
         patch.object(settings, "LOGIN_RATE_LIMIT_PER_MINUTE", 1), \
         patch("app.middleware.rate_limit._get_redis", AsyncMock(return_value=None)):
        first = await client.post("/api/auth/login", json=body, headers={"X-Forwarded-For": "203.0.113.9"})
        spoofed = await client.post("/api/auth/login", json=body, headers={
            "X-Forwarded-For": "198.51.100.7, 203.0.113.9", "X-Real-IP": "198.51.100.8"})
    keys = list(_fallback_store)
    _fallback_store.clear()
    assert first.status_code != 429
    assert spoofed.status_code == 429
    assert keys == ["ratelimit:login:203.0.113.9"]


def test_spoofed_x_real_ip_is_ignored():
    assert _ip("10.0.0.2", "10.0.0.2", real_ip="198.51.100.8") == "10.0.0.2"


def test_proxy_inside_cidr():
    assert _ip("172.16.0.0/12", "172.18.0.5", xff="203.0.113.9, 172.18.0.3") == "203.0.113.9"


def test_single_ip_proxy():
    assert _ip("10.0.0.2", "10.0.0.2", xff="203.0.113.9") == "203.0.113.9"


def test_all_hops_trusted_uses_direct():
    assert _ip("10.0.0.2,10.0.0.3", "10.0.0.2", xff="10.0.0.3") == "10.0.0.2"


def test_no_trusted_setting_uses_direct():
    assert _ip("", "203.0.113.9", xff="198.51.100.7") == "203.0.113.9"


def test_direct_not_a_proxy_ignores_headers():
    assert _ip("127.0.0.1,::1", "203.0.113.9", xff="198.51.100.7", real_ip="198.51.100.8") == "203.0.113.9"


def test_name_entry_does_not_break():
    assert _ip("gacha3-frontend,10.0.0.2", "10.0.0.2", xff="203.0.113.9") == "203.0.113.9"
