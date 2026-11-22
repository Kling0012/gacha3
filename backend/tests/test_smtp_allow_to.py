"""宛先の許可リスト（2026-11-22）: SMTP_ALLOW_TO に合う宛先だけ本物の SMTP、合わなければ mailpit などの逃がし先へ。空なら今まで通り。"""
import logging
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.services import email as email_module
from app.services.email import send_email


def _s(**o):
    base = dict(SMTP_ENABLED=True, SMTP_HOST="klinglab.sakura.ne.jp", SMTP_PORT=465, SMTP_USERNAME="admin@klinglab.site",
                SMTP_PASSWORD="secret-pw", SMTP_FROM="admin@klinglab.site", SMTP_SKIP_SSL_VERIFY=False, SMTP_STARTTLS=True,
                SMTP_ALLOW_TO="", SMTP_FALLBACK_HOST="", SMTP_FALLBACK_PORT=1025)
    base.update(o)
    return SimpleNamespace(**base)


def _send(monkeypatch, to, **o):
    monkeypatch.setattr(email_module, "settings", _s(**o))
    with patch("smtplib.SMTP_SSL") as ssl_, patch("smtplib.SMTP") as plain:
        for m in (ssl_, plain):
            m.return_value.__enter__.return_value = MagicMock()
        ok = send_email(to, "件名", "<p>本文</p>")
    return ok, ssl_, plain


def test_empty_allow_list_sends_everything_to_main(monkeypatch):
    ok, ssl_, plain = _send(monkeypatch, "tester@gachabox.jp")
    assert ok and ssl_.call_args[0][:2] == ("klinglab.sakura.ne.jp", 465) and not plain.called


class _Grab(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def test_allowed_address_goes_main_others_fallback(monkeypatch):
    cfg = dict(SMTP_ALLOW_TO="WGKKUW@gmail.com, @klinglab.site", SMTP_FALLBACK_HOST="mailpit")
    grab = _Grab()
    log = logging.getLogger(email_module.__name__)
    log.addHandler(grab)
    monkeypatch.setattr(log, "level", logging.INFO)
    monkeypatch.setattr(log, "disabled", False)
    ok, ssl_, plain = _send(monkeypatch, "wgkkuw@gmail.com", **cfg)
    assert ok and ssl_.called and not plain.called
    ok, ssl_, plain = _send(monkeypatch, "x@klinglab.site", **cfg)
    assert ok and ssl_.called
    ok, ssl_, plain = _send(monkeypatch, "tester@gachabox.jp", **cfg)
    assert ok and not ssl_.called and plain.call_args[0][:2] == ("mailpit", 1025)
    srv = plain.return_value.__enter__.return_value
    assert not srv.login.called and not srv.starttls.called  # 逃がし先は TLS なし・認証なし
    log.removeHandler(grab)
    text = "\n".join(grab.lines)
    assert "via fallback mailpit:1025 to tester@gachabox.jp" in text
    assert "via klinglab.sakura.ne.jp:465 to wgkkuw@gmail.com" in text
    assert "secret-pw" not in text


def test_not_allowed_and_no_fallback_is_not_sent(monkeypatch):
    ok, ssl_, plain = _send(monkeypatch, "tester@gachabox.jp", SMTP_ALLOW_TO="wgkkuw@gmail.com")
    assert ok is False and not ssl_.called and not plain.called
    # 似た名前のドメインは通さない
    ok, ssl_, _ = _send(monkeypatch, "a@evilklinglab.site", SMTP_ALLOW_TO="@klinglab.site", SMTP_FALLBACK_HOST="mailpit")
    assert not ssl_.called
