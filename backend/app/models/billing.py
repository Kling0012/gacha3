"""有料プラン・招待コード・ログインの方法・デザインの表（2026-11-24 設計案 v13）。

全部足すだけの表。既存の表の値の意味は変えない。BILLING_ENABLED が false の設置では
どの表も読まれても書かれてもしない（services/entitlements.tier_of は 0 を返す）。
"""
from sqlalchemy import (
    JSON, BigInteger, Boolean, Column, DateTime, ForeignKey, Integer, LargeBinary, String, UniqueConstraint,
)
from sqlalchemy.sql import func

from app.database import Base


class Entitlement(Base):
    """有料分の権利。1 行 = ある期間 tier を持つ。subscription・ticket・admin の 3 つの出どころ。"""
    __tablename__ = "entitlements"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    tier = Column(Integer, nullable=False)  # 300 | 500
    source = Column(String(20), nullable=False)  # subscription | ticket | admin
    starts_at = Column(DateTime(timezone=True), nullable=False)
    ends_at = Column(DateTime(timezone=True), nullable=True)  # NULL = 期限なし
    ref_id = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Subscription(Base):
    __tablename__ = "subscriptions"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    provider = Column(String(20), nullable=False, default="stripe")
    customer_id = Column(String(100), nullable=True, index=True)
    subscription_id = Column(String(100), nullable=True, index=True)
    price = Column(String(100), nullable=True)
    tier = Column(Integer, nullable=True)
    status = Column(String(30), nullable=True)
    current_period_end = Column(DateTime(timezone=True), nullable=True)
    cancel_at = Column(DateTime(timezone=True), nullable=True)
    cancel_at_period_end = Column(Boolean, nullable=False, default=False, server_default="0")
    pending_tier = Column(Integer, nullable=True)  # 下げる予約（期間の終わりに切り替える）
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class BillingEvent(Base):
    """Webhook の重複を捨てるための受け取り記録。"""
    __tablename__ = "billing_events"

    id = Column(Integer, primary_key=True)
    event_id = Column(String(100), nullable=False, unique=True)
    type = Column(String(100), nullable=False)
    received_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CheckoutIntent(Base):
    """Checkout の作成前から鍵だけを確保し、URL を同じ意図で使い回す。payload は保存しない。"""
    __tablename__ = "checkout_intents"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    tier = Column(Integer, nullable=False)
    idempotency_key = Column(String(100), nullable=False)
    session_id = Column(String(100), nullable=True)
    url = Column(String(1000), nullable=True)
    created_at = Column(DateTime(timezone=True), default=func.now(), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), default=func.now(), server_default=func.now(), onupdate=func.now(), nullable=False)
    __table_args__ = (UniqueConstraint("user_id", "tier", name="uq_checkout_intents_user_tier"),)


class DuplicateSubscription(Base):
    """同じ利用者の有効なサブスクが重なった事実だけを残す（自動解約はしない）。"""
    __tablename__ = "duplicate_subscriptions"

    id = Column(Integer, primary_key=True)
    event_id = Column(String(100), nullable=False, unique=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    subscription_id = Column(String(100), nullable=False, unique=True)
    detected_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ReferralCode(Base):
    """利用者どうしの招待コード（サイト管理の招待 invitation_tokens とは別）。1 人 1 つの有効なコード。"""
    __tablename__ = "referral_codes"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    code = Column(String(16), nullable=False, unique=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)


class Referral(Base):
    """招待コードの登録。invitee_id が unique なので 1 アカウント 1 回だけ。"""
    __tablename__ = "referrals"

    id = Column(Integer, primary_key=True)
    inviter_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    invitee_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    code_id = Column(Integer, ForeignKey("referral_codes.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(20), nullable=False, default="pending")  # pending | granted | blocked（招待した側の上限は無い、q-inviter-cap=B）
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    granted_at = Column(DateTime(timezone=True), nullable=True)


class ReferralBlock(Base):
    """削除したアカウントのメール・外部ログインのハッシュ。作り直した人には招待の特典を付けない。"""
    __tablename__ = "referral_blocklist"

    id = Column(Integer, primary_key=True)
    hash = Column(String(64), nullable=False, index=True)
    kind = Column(String(20), nullable=False)  # email | google | discord | x
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class InviteTicket(Base):
    """招待の特典のチケット。1 枚 = 500 円プランを 2 週間。期限なし。"""
    __tablename__ = "invite_tickets"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    referral_id = Column(Integer, ForeignKey("referrals.id", ondelete="SET NULL"), nullable=True)
    granted_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    used_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)


class EmailVerification(Base):
    """登録の後のメール確認の 6 桁のコード（password_reset_tokens と同じ形）。"""
    __tablename__ = "email_verifications"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    email = Column(String(255), nullable=True)  # X でメールが返らない人が入力した宛先
    code_hash = Column(String(128), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    attempts = Column(Integer, nullable=False, default=0, server_default="0")
    used_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AuthIdentity(Base):
    """外部ログイン（google・discord・x）。同じメールでも既存のアカウントに勝手に結び付けない。"""
    __tablename__ = "auth_identities"
    __table_args__ = (UniqueConstraint("provider", "subject", name="uq_auth_identities_provider_subject"),)

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    provider = Column(String(20), nullable=False)
    subject = Column(String(255), nullable=False)
    email = Column(String(255), nullable=True)
    email_verified = Column(Boolean, nullable=False, default=False, server_default="0")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class WebAuthnCredential(Base):
    __tablename__ = "webauthn_credentials"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    credential_id = Column(String(1024), nullable=False, unique=True)  # base64url
    public_key = Column(LargeBinary, nullable=False)
    sign_count = Column(BigInteger, nullable=False, default=0, server_default="0")
    transports = Column(JSON, nullable=True)
    name = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_used_at = Column(DateTime(timezone=True), nullable=True)


class Theme(Base):
    """受け取りページのデザイン（配信者ごとの既定）。projects.theme_id で個別にも持てる。"""
    __tablename__ = "themes"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=True)
    is_default = Column(Boolean, nullable=False, default=False, server_default="0")
    tokens = Column(JSON, nullable=True)
    bg_image_id = Column(Integer, ForeignKey("design_images.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class CardDesign(Base):
    """結果のカードの設定（テンプレート・縦横・品目が多い時の見せ方・ウォーターマーク）。"""
    __tablename__ = "card_designs"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=True)
    template = Column(String(20), nullable=False, default="ribbon")  # ribbon | knight | ticket
    tokens = Column(JSON, nullable=True)
    image_id = Column(Integer, ForeignKey("design_images.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class DesignImage(Base):
    """デザイン用の画像（容量に数えない、20 枚まで）。"""
    __tablename__ = "design_images"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    path = Column(String(500), nullable=False)
    bytes = Column(BigInteger, nullable=False, default=0)
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class SharedCard(Base):
    """X 投稿用の共有ページ /c/:id のカード。90 日で消し、容量に数えない。"""
    __tablename__ = "shared_cards"

    id = Column(String(32), primary_key=True)  # 推測できない文字列
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    file_path = Column(String(500), nullable=False)
    title = Column(String(200), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
