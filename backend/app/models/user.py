"""
User model.
"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, BigInteger, JSON, Numeric, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class User(Base):
    """User model for authentication and authorization (streamers)."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    username = Column(String(100), nullable=True)
    site_role = Column(String(20), default="normal", nullable=False)  # super_admin, normal
    is_active = Column(Boolean, default=True, nullable=False)
    storage_quota_bytes = Column(BigInteger, nullable=True)  # NULL = 無制限
    file_expiry_days = Column(Integer, nullable=True)  # NULL = 無期限

    # Security: Login attempt tracking and lockout
    failed_login_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime(timezone=True), nullable=True)

    # Discord: 前の形（サーバー 1 つ）。今は discord_guilds（複数）が正、この 3 列は残しておくだけ（2026-11-22）
    discord_guild_id = Column(String(32), nullable=True)
    discord_guild_name = Column(String(100), nullable=True)
    discord_category_ids = Column(JSON, nullable=True)
    # Discord に送る結果に受け取りリンクを付けるか（既定は付ける＝今まで通り）
    discord_send_link = Column(Boolean, nullable=False, default=True, server_default="1")
    # 1pt を何円とみなすか（ダッシュボードの売上・利益率、B-6）。NULL = 利益率を出さない
    pt_yen_rate = Column(Numeric(10, 4), nullable=True)
    # 有料化・ログインの方法（2026-11-24）。足すだけ、既存の人は NULL のまま
    email_verified_at = Column(DateTime(timezone=True), nullable=True)
    last_mode = Column(String(10), nullable=True)  # streamer | viewer（最後に使った方）。NULL = 配信者
    index_design_link_id = Column(Integer, nullable=True)  # /me の索引をどの受け取りページのデザインに合わせるか
    password_disabled = Column(Boolean, nullable=False, default=False, server_default="0")
    # ログインの状態の版（#426）。パスワードの再設定・変更・パスワードを止めた時に上げ、前の access/refresh token を無効にする
    token_version = Column(Integer, nullable=False, default=0, server_default="0")
    terms_agreed_at = Column(DateTime(timezone=True), nullable=True)  # 利用規約・プライバシーポリシーに同意した時刻（登録の時、外部ログインの作成も #306 から）。NULL = 記録なし（前からいる人・#306 より前の外部ログイン）
    # 画面の上の案内（初回ガイド）の進み具合（#350）。NULL = 記録なし＝案内の申し出を出さない（前からいる人）
    ui_tour = Column(JSON, nullable=True)
    # 受け取りページの配信者欄（#390）。どれも空なら今まで通り名前だけ
    profile_handle = Column(String(50), nullable=True)
    # files.owner_id が users を指すので循環する。use_alter で表を作る順の循環を切る
    profile_icon_file_id = Column(Integer, ForeignKey("files.id", ondelete="SET NULL", use_alter=True, name="fk_users_profile_icon_file_id"), nullable=True)
    profile_bio = Column(String(160), nullable=True)
    profile_links = Column(JSON, nullable=True)  # [{url}] 最大 3 つ
    profile_show_next = Column(Boolean, nullable=False, default=False, server_default="0")
    # ログインなしの端末の持ち主（#389）。ログイン・メールの対象にしない。端末の目印は sha256 だけを持つ
    is_guest = Column(Boolean, nullable=False, default=False, server_default="0")
    guest_key_hash = Column(String(64), unique=True, index=True, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    uploaded_files = relationship("File", back_populates="uploader", lazy="raise", foreign_keys="File.uploaded_by")
    owned_projects = relationship("Project", back_populates="owner", lazy="raise")

    def __repr__(self):
        return f"<User(id={self.id}, email={self.email})>"
