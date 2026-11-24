"""有料化・招待コード・ログインの方法・デザインの土台（2026-11-24 設計案 v13）。

足すだけ: entitlements・subscriptions・billing_events・referral_codes・referrals・referral_blocklist・
invite_tickets・email_verifications・auth_identities・webauthn_credentials・design_images・themes・
card_designs・shared_cards の表、users.email_verified_at・last_mode・index_design_link_id・password_disabled、
discord_guilds.enabled（既存の行は全部 true＝今まで通り届く）、projects.theme_id。
既存の値は書き換えない（storage_quota_bytes も触らない）。down は足した物を消すだけ。

Revision ID: paid_foundation_001
Revises: discord_channel_per_guild_001
Create Date: 2026-11-24 17:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "paid_foundation_001"
down_revision = "discord_channel_per_guild_001"
branch_labels = None
depends_on = None


def _ts(name, **kw):
    return sa.Column(name, sa.DateTime(timezone=True), **kw)


def _now(name):
    return _ts(name, server_default=sa.func.now(), nullable=False)


def _uid():
    return sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "entitlements",
        sa.Column("id", sa.Integer(), primary_key=True), _uid(),
        sa.Column("tier", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        _ts("starts_at", nullable=False), _ts("ends_at", nullable=True),
        sa.Column("ref_id", sa.String(100), nullable=True), _now("created_at"),
    )
    op.create_index("ix_entitlements_user_id", "entitlements", ["user_id"])
    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("provider", sa.String(20), nullable=False, server_default="stripe"),
        sa.Column("customer_id", sa.String(100), nullable=True),
        sa.Column("subscription_id", sa.String(100), nullable=True),
        sa.Column("price", sa.String(100), nullable=True),
        sa.Column("tier", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(30), nullable=True),
        _ts("current_period_end", nullable=True),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("pending_tier", sa.Integer(), nullable=True),
        _ts("updated_at", server_default=sa.func.now(), nullable=True),
    )
    op.create_index("ix_subscriptions_customer_id", "subscriptions", ["customer_id"])
    op.create_index("ix_subscriptions_subscription_id", "subscriptions", ["subscription_id"])
    op.create_table(
        "billing_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.String(100), nullable=False, unique=True),
        sa.Column("type", sa.String(100), nullable=False), _now("received_at"),
    )
    op.create_table(
        "referral_codes",
        sa.Column("id", sa.Integer(), primary_key=True), _uid(),
        sa.Column("code", sa.String(16), nullable=False, unique=True),
        _now("created_at"), _ts("revoked_at", nullable=True),
    )
    op.create_index("ix_referral_codes_user_id", "referral_codes", ["user_id"])
    op.create_table(
        "referrals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("inviter_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("invitee_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("code_id", sa.Integer(), sa.ForeignKey("referral_codes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        _now("created_at"), _ts("granted_at", nullable=True),
    )
    op.create_index("ix_referrals_inviter_id", "referrals", ["inviter_id"])
    op.create_table(
        "referral_blocklist",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("hash", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False), _now("created_at"),
    )
    op.create_index("ix_referral_blocklist_hash", "referral_blocklist", ["hash"])
    op.create_table(
        "invite_tickets",
        sa.Column("id", sa.Integer(), primary_key=True), _uid(),
        sa.Column("referral_id", sa.Integer(), sa.ForeignKey("referrals.id", ondelete="SET NULL"), nullable=True),
        _now("granted_at"), _ts("used_at", nullable=True), _ts("expires_at", nullable=True),
    )
    op.create_index("ix_invite_tickets_user_id", "invite_tickets", ["user_id"])
    op.create_table(
        "email_verifications",
        sa.Column("id", sa.Integer(), primary_key=True), _uid(),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("code_hash", sa.String(128), nullable=False),
        _ts("expires_at", nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        _ts("used_at", nullable=True), _now("created_at"),
    )
    op.create_index("ix_email_verifications_user_id", "email_verifications", ["user_id"])
    op.create_table(
        "auth_identities",
        sa.Column("id", sa.Integer(), primary_key=True), _uid(),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        _now("created_at"),
        sa.UniqueConstraint("provider", "subject", name="uq_auth_identities_provider_subject"),
    )
    op.create_index("ix_auth_identities_user_id", "auth_identities", ["user_id"])
    op.create_table(
        "webauthn_credentials",
        sa.Column("id", sa.Integer(), primary_key=True), _uid(),
        sa.Column("credential_id", sa.String(1024), nullable=False, unique=True),
        sa.Column("public_key", sa.LargeBinary(), nullable=False),
        sa.Column("sign_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("transports", sa.JSON(), nullable=True),
        sa.Column("name", sa.String(100), nullable=True),
        _now("created_at"), _ts("last_used_at", nullable=True),
    )
    op.create_index("ix_webauthn_credentials_user_id", "webauthn_credentials", ["user_id"])
    op.create_table(
        "design_images",
        sa.Column("id", sa.Integer(), primary_key=True), _uid(),
        sa.Column("path", sa.String(500), nullable=False),
        sa.Column("bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        _now("created_at"),
    )
    op.create_index("ix_design_images_user_id", "design_images", ["user_id"])
    op.create_table(
        "themes",
        sa.Column("id", sa.Integer(), primary_key=True), _uid(),
        sa.Column("name", sa.String(100), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("tokens", sa.JSON(), nullable=True),
        sa.Column("bg_image_id", sa.Integer(), sa.ForeignKey("design_images.id", ondelete="SET NULL"), nullable=True),
        _now("created_at"), _ts("updated_at", server_default=sa.func.now(), nullable=True),
    )
    op.create_index("ix_themes_user_id", "themes", ["user_id"])
    op.create_table(
        "card_designs",
        sa.Column("id", sa.Integer(), primary_key=True), _uid(),
        sa.Column("name", sa.String(100), nullable=True),
        sa.Column("template", sa.String(20), nullable=False, server_default="ribbon"),
        sa.Column("tokens", sa.JSON(), nullable=True),
        sa.Column("image_id", sa.Integer(), sa.ForeignKey("design_images.id", ondelete="SET NULL"), nullable=True),
        _now("created_at"), _ts("updated_at", server_default=sa.func.now(), nullable=True),
    )
    op.create_index("ix_card_designs_user_id", "card_designs", ["user_id"])
    op.create_table(
        "shared_cards",
        sa.Column("id", sa.String(32), primary_key=True), _uid(),
        sa.Column("file_path", sa.String(500), nullable=False),
        sa.Column("title", sa.String(200), nullable=True),
        _now("created_at"), _ts("expires_at", nullable=False),
    )
    op.create_index("ix_shared_cards_user_id", "shared_cards", ["user_id"])

    op.add_column("users", _ts("email_verified_at", nullable=True))
    op.add_column("users", sa.Column("last_mode", sa.String(10), nullable=True))
    op.add_column("users", sa.Column("index_design_link_id", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("password_disabled", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("discord_guilds", sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("projects", sa.Column("theme_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("projects", "theme_id")
    op.drop_column("discord_guilds", "enabled")
    for c in ("password_disabled", "index_design_link_id", "last_mode", "email_verified_at"):
        op.drop_column("users", c)
    for t in ("shared_cards", "card_designs", "themes", "design_images", "webauthn_credentials",
              "auth_identities", "email_verifications", "invite_tickets", "referral_blocklist",
              "referrals", "referral_codes", "billing_events", "subscriptions", "entitlements"):
        op.drop_table(t)
