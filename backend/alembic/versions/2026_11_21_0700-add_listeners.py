"""リスナーの「人」の層（D1）と、Discord を人・配信者の側へ（D3）。利用者 2026-11-21 20:03。

- listeners を足し、今のリスナー（targets）を 1 行ずつ、そのまま 1 人の「人」にする。名前が同じでもまとめない。
- targets.listener_id を足す。受け取りリンク（dl_token）・記録・プロジェクトは 1 行も変えない。
- Discord: 送り先のチャンネルは targets → listeners、サーバーとカテゴリは projects → users（配信者に 1 つ。
  1 人が複数のプロジェクトでつないでいたら、id の小さいプロジェクトの物）。元の列は残し、down で書き戻す。

down: 人の層の送り先・サーバーを元の列に書き戻してから、足した物を消す（乗り換え後にした「まとめる」だけが消える）。

Revision ID: add_listeners_001
Revises: drop_target_webhook_001
Create Date: 2026-11-21 07:00:00
"""
import re
import secrets
import unicodedata

import sqlalchemy as sa
from alembic import op

revision = "add_listeners_001"
down_revision = "drop_target_webhook_001"
branch_labels = None
depends_on = None


def _key(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s or "")).lower()


def upgrade() -> None:
    op.create_table(
        "listeners",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("name_key", sa.String(255), nullable=False),
        sa.Column("dl_token", sa.String(64), nullable=False),
        sa.Column("discord_channel_id", sa.String(32), nullable=True),
        sa.Column("discord_last_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("discord_last_error", sa.String(200), nullable=True),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_listeners_id", "listeners", ["id"])
    op.create_index("ix_listeners_owner_id", "listeners", ["owner_id"])
    op.create_index("ix_listeners_name_key", "listeners", ["name_key"])
    op.create_index("ix_listeners_dl_token", "listeners", ["dl_token"], unique=True)
    op.add_column("targets", sa.Column("listener_id", sa.Integer(), sa.ForeignKey("listeners.id", name="fk_targets_listener_id"), nullable=True))
    op.create_index("ix_targets_listener_id", "targets", ["listener_id"])
    op.add_column("users", sa.Column("discord_guild_id", sa.String(32), nullable=True))
    op.add_column("users", sa.Column("discord_guild_name", sa.String(100), nullable=True))
    op.add_column("users", sa.Column("discord_category_ids", sa.JSON(), nullable=True))

    bind = op.get_bind()
    rows = bind.execute(sa.text(
        "select t.id, t.name, t.archived_name, t.is_archived, t.archived_at, t.created_at, t.discord_channel_id, "
        "t.discord_last_sent_at, t.discord_last_error, p.created_by from targets t join projects p on p.id = t.project_id order by t.id"
    )).fetchall()
    ins = sa.text(
        "insert into listeners (owner_id, name, name_key, dl_token, discord_channel_id, discord_last_sent_at, discord_last_error, "
        "is_archived, archived_at, created_at) values (:o, :n, :k, :d, :c, :s, :e, :a, :aa, :ca)"
    )
    for r in rows:
        name = (r.archived_name if r.is_archived and r.archived_name else r.name)
        bind.execute(ins, {"o": r.created_by, "n": name, "k": _key(name), "d": secrets.token_urlsafe(48), "c": r.discord_channel_id,
                           "s": r.discord_last_sent_at, "e": r.discord_last_error, "a": bool(r.is_archived), "aa": r.archived_at, "ca": r.created_at})
        lid = bind.execute(sa.text("select max(id) from listeners")).scalar()
        bind.execute(sa.text("update targets set listener_id = :l where id = :t"), {"l": lid, "t": r.id})

    for u in bind.execute(sa.text(
        "select created_by, discord_guild_id, discord_guild_name, discord_category_ids from projects "
        "where discord_guild_id is not null order by id"
    )).fetchall():
        bind.execute(sa.text(
            "update users set discord_guild_id = :g, discord_guild_name = :n, discord_category_ids = :c "
            "where id = :u and discord_guild_id is null"
        ).bindparams(sa.bindparam("c", type_=sa.JSON())), {"g": u.discord_guild_id, "n": u.discord_guild_name, "c": u.discord_category_ids, "u": u.created_by})


def downgrade() -> None:
    bind = op.get_bind()
    # 書き戻し: 送り先は参加の記録へ、サーバーとカテゴリは配信者の全プロジェクトへ
    bind.execute(sa.text(
        "update targets set discord_channel_id = (select l.discord_channel_id from listeners l where l.id = targets.listener_id), "
        "discord_last_sent_at = (select l.discord_last_sent_at from listeners l where l.id = targets.listener_id), "
        "discord_last_error = (select l.discord_last_error from listeners l where l.id = targets.listener_id) "
        "where listener_id is not null"
    ))
    for u in bind.execute(sa.text("select id, discord_guild_id, discord_guild_name, discord_category_ids from users")).fetchall():
        bind.execute(sa.text(
            "update projects set discord_guild_id = :g, discord_guild_name = :n, discord_category_ids = :c where created_by = :u"
        ).bindparams(sa.bindparam("c", type_=sa.JSON())), {"g": u.discord_guild_id, "n": u.discord_guild_name, "c": u.discord_category_ids, "u": u.id})
    op.drop_column("users", "discord_category_ids")
    op.drop_column("users", "discord_guild_name")
    op.drop_column("users", "discord_guild_id")
    op.drop_index("ix_targets_listener_id", table_name="targets")
    with op.batch_alter_table("targets") as b:
        b.drop_constraint("fk_targets_listener_id", type_="foreignkey")
        b.drop_column("listener_id")
    op.drop_index("ix_listeners_dl_token", table_name="listeners")
    op.drop_index("ix_listeners_name_key", table_name="listeners")
    op.drop_index("ix_listeners_owner_id", table_name="listeners")
    op.drop_index("ix_listeners_id", table_name="listeners")
    op.drop_table("listeners")
