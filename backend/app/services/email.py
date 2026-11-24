"""
Email service for sending invitation and notification emails.
Uses standard library smtplib with STARTTLS.
"""
import smtplib
import ssl
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.header import Header
from app.config import settings

logger = logging.getLogger(__name__)


def _allowed(to: str) -> bool:
    """SMTP_ALLOW_TO が空なら全部許す。アドレス（大文字小文字は見ない）か @ドメインで照らす。"""
    rules = [r.strip().lower() for r in (getattr(settings, "SMTP_ALLOW_TO", "") or "").split(",") if r.strip()]
    if not rules:
        return True
    addr = to.strip().lower()
    return any(addr == r or (r.startswith("@") and addr.endswith(r)) for r in rules)


def smtp_route(to: str) -> str:
    """'main'（SMTP_HOST）か 'fallback'（SMTP_FALLBACK_HOST）か 'drop'（許可外で逃がし先も無い）。"""
    if _allowed(to):
        return "main"
    return "fallback" if getattr(settings, "SMTP_FALLBACK_HOST", "") else "drop"


def send_email(to: str, subject: str, html_body: str, text_body: str | None = None) -> bool:
    """
    Send an email via SMTP.
    Supports both SSL/TLS (port 465) and STARTTLS (port 587).
    Returns True if successful, False otherwise.
    """
    if not settings.SMTP_ENABLED:
        logger.info(f"[EMAIL DISABLED] To: {to}, Subject: {subject}")
        return True

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = Header(subject, "utf-8")
        msg["From"] = settings.SMTP_FROM
        msg["To"] = to

        if text_body:
            msg.attach(MIMEText(text_body, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        route = smtp_route(to)
        if route == "drop":
            logger.warning(f"Email not sent (SMTP_ALLOW_TO に無い宛先・逃がし先なし) to {to}: {subject}")
            return False
        if route == "fallback":
            with smtplib.SMTP(settings.SMTP_FALLBACK_HOST, getattr(settings, "SMTP_FALLBACK_PORT", 1025), timeout=10) as server:
                server.sendmail(settings.SMTP_FROM, to, msg.as_bytes())
            logger.info(f"Email sent via fallback {settings.SMTP_FALLBACK_HOST}:{settings.SMTP_FALLBACK_PORT} to {to}: {subject}")
            return True

        context = ssl.create_default_context()
        
        # 開発環境用：SSL証明書検証をスキップ
        if settings.SMTP_SKIP_SSL_VERIFY:
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        
        # Port 465 uses SMTP_SSL, Port 587 uses SMTP with STARTTLS
        if settings.SMTP_PORT == 465:
            with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, context=context, timeout=10) as server:
                # 認証情報が空の場合は認証なしで送信（mailpit 等の開発用SMTPサーバー向け）
                if settings.SMTP_USERNAME:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                server.sendmail(settings.SMTP_FROM, to, msg.as_bytes())
        else:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                server.ehlo()
                if getattr(settings, "SMTP_STARTTLS", True):
                    server.starttls(context=context)
                    server.ehlo()
                # 認証情報が空の場合は認証なしで送信（mailpit 等の開発用SMTPサーバー向け）
                if settings.SMTP_USERNAME:
                    server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                server.sendmail(settings.SMTP_FROM, to, msg.as_bytes())

        logger.info(f"Email sent via {settings.SMTP_HOST}:{settings.SMTP_PORT} to {to}: {subject}")
        return True

    except Exception as e:
        logger.error(f"Failed to send email to {to}: {e}")
        return False


def send_invitation_email(to: str, invite_url: str, site_role: str, expires_at: str) -> bool:
    """
    Send an invitation email with the registration URL.
    """
    role_label = "サイト管理者" if site_role == "super_admin" else "通常ユーザー"

    subject = "【ガチャボックス】招待のご案内"

    html_body = f"""
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family: sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; color: #333;">
  <h2 style="color: #2563eb;">ガチャボックス への招待</h2>
  <p>以下のリンクからアカウントを作成してください。</p>
  <div style="background: #f3f4f6; border-radius: 8px; padding: 16px; margin: 24px 0;">
    <p style="margin: 0 0 8px; font-size: 13px; color: #6b7280;">招待リンク（クリックして登録）</p>
    <a href="{invite_url}" style="display: inline-block; background: #2563eb; color: white; padding: 12px 24px; border-radius: 6px; text-decoration: none; font-weight: bold;">
      アカウントを作成する
    </a>
    <p style="margin: 12px 0 0; font-size: 12px; color: #9ca3af; word-break: break-all;">{invite_url}</p>
  </div>
  <ul style="font-size: 14px; color: #4b5563; line-height: 1.8;">
    <li><strong>権限:</strong> {role_label}</li>
    <li><strong>有効期限:</strong> {expires_at}</li>
  </ul>
  <p style="font-size: 13px; color: #9ca3af; margin-top: 32px;">
    このメールに心当たりがない場合は無視してください。
  </p>
</body>
</html>
"""

    text_body = f"""ガチャボックス へのご招待

以下のリンクからアカウントを作成してください。

招待リンク: {invite_url}

権限: {role_label}
有効期限: {expires_at}

このメールに心当たりがない場合は無視してください。
"""

    return send_email(to, subject, html_body, text_body)


def send_password_reset_email(to: str, reset_code: str, expires_minutes: int) -> bool:
    """
    Send a password reset email with the verification code.
    """
    subject = "【ガチャボックス】パスワードリセットのご案内"

    html_body = f"""
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family: sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; color: #333;">
  <h2 style="color: #2563eb;">パスワードリセット</h2>
  <p>パスワードリセットのリクエストを受け付けました。</p>
  <p>以下の認証コードを入力して、パスワードを再設定してください。</p>
  <div style="background: #f3f4f6; border-radius: 8px; padding: 24px; margin: 24px 0; text-align: center;">
    <p style="margin: 0 0 8px; font-size: 13px; color: #6b7280;">認証コード</p>
    <p style="margin: 0; font-size: 32px; font-weight: bold; letter-spacing: 8px; color: #1f2937;">{reset_code}</p>
  </div>
  <p style="font-size: 14px; color: #4b5563;">
    この認証コードの有効期限は <strong>{expires_minutes}分</strong> です。
  </p>
  <p style="font-size: 13px; color: #9ca3af; margin-top: 32px;">
    このメールに心当たりがない場合は無視してください。<br>
    パスワードは変更されません。
  </p>
</body>
</html>
"""

    text_body = f"""パスワードリセット

パスワードリセットのリクエストを受け付けました。
以下の認証コードを入力して、パスワードを再設定してください。

認証コード: {reset_code}

この認証コードの有効期限は {expires_minutes}分 です。

このメールに心当たりがない場合は無視してください。
パスワードは変更されません。
"""

    return send_email(to, subject, html_body, text_body)


def send_verify_email(to: str, code: str, expires_minutes: int) -> bool:
    """メールアドレスの確認コード（2026-11-24）。"""
    subject = "【ガチャボックス】メールアドレスの確認"
    html_body = f"""
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"></head>
<body style="font-family: sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; color: #333;">
  <h2 style="color: #2563eb;">メールアドレスの確認</h2>
  <p>以下の確認コードを画面に入力してください。</p>
  <div style="background: #f3f4f6; border-radius: 8px; padding: 24px; margin: 24px 0; text-align: center;">
    <p style="margin: 0 0 8px; font-size: 13px; color: #6b7280;">確認コード</p>
    <p style="margin: 0; font-size: 32px; font-weight: bold; letter-spacing: 8px; color: #1f2937;">{code}</p>
  </div>
  <p style="font-size: 14px; color: #4b5563;">この確認コードの有効期限は <strong>{expires_minutes}分</strong> です。</p>
  <p style="font-size: 13px; color: #9ca3af; margin-top: 32px;">このメールに心当たりがない場合は無視してください。</p>
</body>
</html>
"""
    text_body = f"""メールアドレスの確認

以下の確認コードを画面に入力してください。

確認コード: {code}

この確認コードの有効期限は {expires_minutes}分 です。
このメールに心当たりがない場合は無視してください。
"""
    return send_email(to, subject, html_body, text_body)
