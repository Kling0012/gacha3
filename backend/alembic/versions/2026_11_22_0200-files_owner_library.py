"""景品ファイルを配信者の持ち物（景品ライブラリ）にする（利用者 2026-11-22 16:03）。

- files.owner_id を足し、今の行は持ち主のプロジェクトの配信者（projects.created_by）を入れる。
  上げた人（uploaded_by）は変えない。どのファイルも今まで通り同じ実体・同じ在庫・同じ id。
- files.project_id は「最初に上げたプロジェクト」の記録として残し、空を許す
  （プロジェクトを消しても景品ファイルは残すため、そのとき空にする）。

down: project_id が空の行（プロジェクトを消した後に残した景品）があると戻せないので止める。
無ければ owner_id を消し、project_id を元の NOT NULL に戻す。

Revision ID: files_owner_library_001
Revises: add_rolls_set_target_idx_001
Create Date: 2026-11-22 02:00:00
"""
import sqlalchemy as sa
from alembic import op

revision = "files_owner_library_001"
down_revision = "add_rolls_set_target_idx_001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("files", sa.Column("owner_id", sa.Integer(), nullable=True))
    op.execute("update files set owner_id = (select p.created_by from projects p where p.id = files.project_id)")
    with op.batch_alter_table("files") as b:
        b.alter_column("owner_id", existing_type=sa.Integer(), nullable=False)
        b.alter_column("project_id", existing_type=sa.Integer(), nullable=True)
        b.create_foreign_key("fk_files_owner_id", "users", ["owner_id"], ["id"])
    op.create_index("ix_files_owner_id", "files", ["owner_id"])


def downgrade() -> None:
    bind = op.get_bind()
    left = bind.execute(sa.text("select count(*) from files where project_id is null")).scalar()
    if left:
        raise RuntimeError(f"project_id が空の景品ファイルが {left} 件あるので戻せません（プロジェクトを消した後に残した景品）")
    op.drop_index("ix_files_owner_id", table_name="files")
    with op.batch_alter_table("files") as b:
        b.drop_constraint("fk_files_owner_id", type_="foreignkey")
        b.alter_column("project_id", existing_type=sa.Integer(), nullable=False)
        b.drop_column("owner_id")
