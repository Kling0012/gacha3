"""
Email service tests — SMTP auth and transport behavior.

Verifies that empty SMTP credentials skip login (for local dev SMTP like
mailpit), configured credentials authenticate, and disabled SMTP short-circuits.
"""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.services import email as email_module
from app.services.email import send_email


def _settings(**overrides) -> SimpleNamespace:
    """Build a minimal settings stub for the email service."""
    base = dict(
        SMTP_ENABLED=True,
        SMTP_HOST="mailpit",
        SMTP_PORT=1025,
        SMTP_USERNAME="",
        SMTP_PASSWORD="",
        SMTP_FROM="gachabox-dev@localhost",
        SMTP_SKIP_SSL_VERIFY=False,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


@pytest.mark.asyncio
async def test_send_email_skips_login_when_username_empty(monkeypatch):
    """認証情報が空のSMTPサーバー（mailpit等）では login を呼ばない"""
    monkeypatch.setattr(email_module, "settings", _settings())

    with patch("smtplib.SMTP") as mock_smtp:
        server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = server

        result = send_email("to@example.com", "件名", "<p>本文</p>")

    assert result is True
    server.starttls.assert_called_once()
    server.login.assert_not_called()
    server.sendmail.assert_called_once()


@pytest.mark.asyncio
async def test_send_email_logs_in_when_username_configured(monkeypatch):
    """認証情報が設定されていれば login を呼ぶ（平文SMTP + STARTTLS）"""
    monkeypatch.setattr(
        email_module,
        "settings",
        _settings(SMTP_HOST="smtp.example.com", SMTP_PORT=587,
                  SMTP_USERNAME="user@example.com", SMTP_PASSWORD="pass"),
    )

    with patch("smtplib.SMTP") as mock_smtp:
        server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = server

        result = send_email("to@example.com", "件名", "<p>本文</p>")

    assert result is True
    server.login.assert_called_once_with("user@example.com", "pass")
    server.sendmail.assert_called_once()


@pytest.mark.asyncio
async def test_send_email_ssl_port_uses_smtp_ssl(monkeypatch):
    """ポート465では SMTP_SSL を使い、認証情報があれば login する"""
    monkeypatch.setattr(
        email_module,
        "settings",
        _settings(SMTP_HOST="smtp.example.com", SMTP_PORT=465,
                  SMTP_USERNAME="user@example.com", SMTP_PASSWORD="pass"),
    )

    with patch("smtplib.SMTP_SSL") as mock_smtp_ssl:
        server = MagicMock()
        mock_smtp_ssl.return_value.__enter__.return_value = server

        result = send_email("to@example.com", "件名", "<p>本文</p>")

    assert result is True
    server.login.assert_called_once_with("user@example.com", "pass")
    server.sendmail.assert_called_once()


@pytest.mark.asyncio
async def test_send_email_ssl_port_skips_login_without_credentials(monkeypatch):
    """ポート465でも認証情報が空なら login を呼ばない"""
    monkeypatch.setattr(email_module, "settings", _settings(SMTP_PORT=465))

    with patch("smtplib.SMTP_SSL") as mock_smtp_ssl:
        server = MagicMock()
        mock_smtp_ssl.return_value.__enter__.return_value = server

        result = send_email("to@example.com", "件名", "<p>本文</p>")

    assert result is True
    server.login.assert_not_called()
    server.sendmail.assert_called_once()


@pytest.mark.asyncio
async def test_send_email_disabled_short_circuits_without_smtp(monkeypatch):
    """SMTP_ENABLED=false なら SMTP に接続せず True を返す"""
    monkeypatch.setattr(email_module, "settings", _settings(SMTP_ENABLED=False))

    with patch("smtplib.SMTP") as mock_smtp, patch("smtplib.SMTP_SSL") as mock_smtp_ssl:
        result = send_email("to@example.com", "件名", "<p>本文</p>")

    assert result is True
    mock_smtp.assert_not_called()
    mock_smtp_ssl.assert_not_called()


@pytest.mark.asyncio
async def test_send_email_returns_false_on_smtp_failure(monkeypatch):
    """SMTP 送信エラー時は例外を握り潰して False を返す"""
    monkeypatch.setattr(email_module, "settings", _settings())

    with patch("smtplib.SMTP") as mock_smtp:
        mock_smtp.return_value.__enter__.side_effect = ConnectionRefusedError("mailpit down")

        result = send_email("to@example.com", "件名", "<p>本文</p>")

    assert result is False
