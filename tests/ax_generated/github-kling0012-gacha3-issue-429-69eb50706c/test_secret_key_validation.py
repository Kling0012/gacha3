"""SECRET_KEY の本番向け検証（issue #429）の受け入れ試験。

対象の入口は ``app.config.Settings``。環境変数や .env を読まずに、
初期化引数だけで検証する。
"""

import pytest
from pydantic import ValidationError

from app.config import Settings


DEFAULT_SECRET_KEY = "your-secret-key-change-in-production"
PRODUCTION_PLACEHOLDER = "CHANGE_ME_STRONG_SECRET_KEY"
SHORT_SECRET_KEY = "example-" + "a" * 23
STRONG_SECRET_KEY = "example-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
EXACT_32_SECRET_KEY = "example-" + "a" * 24
CHANGE_MARKER_SECRET_KEY = "example-strong-key-with-change-marker-0123456789"
ROOT_SAMPLE_SECRET_KEY = "change-me-generate-with-python-secrets"
DEVELOPMENT_CHANGE_SECRET_KEY = "dev-secret-key-change-in-production-use-secrets-token-urlsafe-32"


def _settings(**overrides):
    return Settings(_env_file=None, **overrides)


def _assert_secret_key_rejected(**overrides):
    with pytest.raises(ValidationError):
        _settings(**overrides)


def test_settings_production_placeholder_secret_key_is_rejected():
    """本番では見本の CHANGE_ME 鍵を ValidationError にする"""
    _assert_secret_key_rejected(
        ENVIRONMENT="production",
        SECRET_KEY=PRODUCTION_PLACEHOLDER,
    )


def test_settings_production_short_secret_key_is_rejected():
    """本番では 32 文字未満の鍵を ValidationError にする"""
    _assert_secret_key_rejected(
        ENVIRONMENT="production",
        SECRET_KEY=SHORT_SECRET_KEY,
    )


def test_settings_production_secret_key_containing_change_is_rejected():
    """本番では change を含む鍵を ValidationError にする"""
    _assert_secret_key_rejected(
        ENVIRONMENT="production",
        SECRET_KEY=CHANGE_MARKER_SECRET_KEY,
    )


def test_settings_production_root_sample_secret_key_is_rejected():
    """本番ではルートの .env.prod.example の見本値も ValidationError にする"""
    _assert_secret_key_rejected(
        ENVIRONMENT="production",
        SECRET_KEY=ROOT_SAMPLE_SECRET_KEY,
    )


def test_settings_production_key_exactly_32_chars_is_accepted():
    """32 文字ちょうどの鍵は短い鍵として断らない"""
    settings = _settings(ENVIRONMENT="production", SECRET_KEY=EXACT_32_SECRET_KEY)
    assert settings.SECRET_KEY == EXACT_32_SECRET_KEY


def test_settings_production_strong_secret_key_is_accepted():
    """本番でも十分に長く change を含まない鍵は起動できる"""
    settings = _settings(ENVIRONMENT="production", SECRET_KEY=STRONG_SECRET_KEY)
    assert settings.SECRET_KEY == STRONG_SECRET_KEY


def test_settings_unknown_environment_treats_placeholder_as_production():
    """知らない ENVIRONMENT の値では見本の鍵を ValidationError にする"""
    _assert_secret_key_rejected(
        ENVIRONMENT="prod",
        SECRET_KEY=PRODUCTION_PLACEHOLDER,
    )


def test_settings_unknown_environment_treats_short_key_as_production():
    """知らない ENVIRONMENT の値では短い鍵を ValidationError にする"""
    _assert_secret_key_rejected(
        ENVIRONMENT="prod",
        SECRET_KEY=SHORT_SECRET_KEY,
    )


def test_settings_unknown_environment_strong_key_is_accepted():
    """知らない ENVIRONMENT の値でも十分な鍵は起動できる"""
    settings = _settings(ENVIRONMENT="prod", SECRET_KEY=STRONG_SECRET_KEY)
    assert settings.SECRET_KEY == STRONG_SECRET_KEY


def test_settings_development_change_marker_secret_key_is_allowed():
    """開発では既存の .env.dev のように change を含む鍵を断らない"""
    settings = _settings(
        ENVIRONMENT="development",
        SECRET_KEY=DEVELOPMENT_CHANGE_SECRET_KEY,
    )
    assert settings.SECRET_KEY == DEVELOPMENT_CHANGE_SECRET_KEY


def test_settings_development_short_secret_key_is_allowed():
    """開発では短い鍵を断らない（既存の開発起動を壊さない）"""
    settings = _settings(ENVIRONMENT="development", SECRET_KEY=SHORT_SECRET_KEY)
    assert settings.SECRET_KEY == SHORT_SECRET_KEY


def test_settings_default_environment_starts_with_default_secret_key(monkeypatch):
    """ENVIRONMENT 未設定の既定（development）は今まで通り起動できる"""
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)

    settings = _settings()

    assert settings.ENVIRONMENT == "development"
    assert settings.SECRET_KEY == DEFAULT_SECRET_KEY
