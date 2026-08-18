"""
Admin credential boot tests — the admin API must not fall back to defaults.

admin_main.py loads ADMIN_USERNAME / ADMIN_PASSWORD at import time and must
refuse to start when either is missing, instead of silently serving
well-known default credentials.
"""
import os
from pathlib import Path

import pytest

from app.admin_main import _require_admin_credential


def test_require_admin_credential_returns_configured_value():
    """設定されていればその値を返す"""
    os.environ["ADMIN_TEST_USER"] = "configured-admin"
    try:
        assert _require_admin_credential("ADMIN_TEST_USER") == "configured-admin"
    finally:
        del os.environ["ADMIN_TEST_USER"]


def test_require_admin_credential_raises_when_missing(monkeypatch):
    """未設定なら RuntimeError（起動失敗・fail fast）"""
    monkeypatch.delenv("ADMIN_TEST_USER", raising=False)
    with pytest.raises(RuntimeError, match="ADMIN_TEST_USER is not set"):
        _require_admin_credential("ADMIN_TEST_USER")


def test_require_admin_credential_rejects_empty_string(monkeypatch):
    """空文字も未設定扱いで拒否する"""
    monkeypatch.setenv("ADMIN_TEST_USER", "")
    with pytest.raises(RuntimeError, match="ADMIN_TEST_USER is not set"):
        _require_admin_credential("ADMIN_TEST_USER")


def test_admin_main_credentials_come_from_environment():
    """admin_main の資格情報は環境変数由来（conftest で設定したテスト値と一致）"""
    from app import admin_main

    assert admin_main.ADMIN_USERNAME == os.environ["ADMIN_USERNAME"]
    assert admin_main.ADMIN_PASSWORD == os.environ["ADMIN_PASSWORD"]


def test_admin_main_source_has_no_default_credentials():
    """資格情報は _require_admin_credential 経由のみ（直接代入・既定値なし）"""
    source = Path(__file__).resolve().parent.parent.joinpath(
        "app", "admin_main.py"
    ).read_text(encoding="utf-8")

    assert "admin123" not in source, "default admin password must not exist in admin_main.py"
    assert 'ADMIN_USERNAME = _require_admin_credential("ADMIN_USERNAME")' in source
    assert 'ADMIN_PASSWORD = _require_admin_credential("ADMIN_PASSWORD")' in source
