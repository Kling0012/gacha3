"""ガチャ並び替えとイベント取り込み API の受け入れ契約。"""

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import op
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from fastapi import status
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gacha import (
    GachaDraw,
    GachaDrawItem,
    GachaPrize,
    GachaSet,
    GachaSetStatus,
    DrawMode,
    ProbabilityMode,
)
from app.models.prize_tag import PrizeTag
from app.models.project import Project, ProjectStatus
from app.models.target import Target
from app.services.gacha_engine import get_project_gacha_sets, get_target_gacha_summary
from app.services.target import get_project_target_pt_totals


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
ORDER_URL = "/api/projects/{project_id}/gacha-sets/order"
IMPORT_URL = "/api/projects/{project_id}/gacha-sets/import"
MIGRATION_ID = "gacha_order_import_001"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _project(db_session, owner_id, name, *, is_solo=False):
    project = Project(
        name=name,
        is_public=True,
        created_by=owner_id,
        status=ProjectStatus.ACTIVE.value,
        is_solo=is_solo,
    )
    db_session.add(project)
    await db_session.commit()
    await db_session.refresh(project)
    return project


async def _gacha(db_session, project_id, name, *, status_value=GachaSetStatus.ACTIVE.value):
    gacha = GachaSet(
        project_id=project_id,
        name=name,
        draw_mode=DrawMode.REPEATABLE.value,
        probability_mode=ProbabilityMode.WEIGHT.value,
        status=status_value,
    )
    db_session.add(gacha)
    await db_session.commit()
    await db_session.refresh(gacha)
    return gacha


async def _prize(db_session, gacha, name, *, tag=None):
    prize = GachaPrize(
        gacha_set_id=gacha.id,
        file_id=None,
        tag_id=tag.id if tag else None,
        name=name,
        weight=1,
        is_lose=False,
    )
    db_session.add(prize)
    await db_session.commit()
    await db_session.refresh(prize)
    return prize


async def _tag(db_session, project, gacha, name, sort_order=0):
    tag = PrizeTag(
        project_id=project.id,
        gacha_set_id=gacha.id,
        name=name,
        color="#111111",
        sort_order=sort_order,
    )
    db_session.add(tag)
    await db_session.commit()
    await db_session.refresh(tag)
    return tag


async def _history(db_session, gacha, target, prize):
    draw = GachaDraw(
        gacha_set_id=gacha.id,
        target_id=target.id,
        first_roll=1,
        roll_count=2,
        pt_total=420,
    )
    db_session.add(draw)
    await db_session.flush()
    item = GachaDrawItem(
        draw_id=draw.id,
        gacha_set_id=gacha.id,
        target_id=target.id,
        gacha_prize_id=prize.id,
        is_pity=True,
        count=2,
        pt_spent=420,
        created_at=gacha.created_at,
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)
    return item


def _migration():
    config = Config(str(REPOSITORY_ROOT / "backend" / "alembic.ini"))
    config.set_main_option("script_location", str(REPOSITORY_ROOT / "backend" / "alembic"))
    try:
        revision = ScriptDirectory.from_config(config).revision_map.get_revision(MIGRATION_ID)
    except Exception:
        pytest.fail(f"migration {MIGRATION_ID} がありません")
    if revision is None:
        pytest.fail(f"migration {MIGRATION_ID} がありません")
    return revision


def test_migration_adds_order_and_solo_columns_and_backfills_created_order():
    revision = _migration()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE projects (id INTEGER PRIMARY KEY, created_by INTEGER NOT NULL)")
        connection.exec_driver_sql(
            "CREATE TABLE gacha_sets (id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, "
            "name VARCHAR(255) NOT NULL, created_at DATETIME)"
        )
        connection.execute(sa.text("INSERT INTO projects (id, created_by) VALUES (1, 1)"))
        connection.execute(
            sa.text(
                "INSERT INTO gacha_sets (id, project_id, name, created_at) VALUES "
                "(30, 1, 'first', '2026-01-01T00:00:00'), "
                "(10, 1, 'second', '2026-01-02T00:00:00')"
            )
        )
        with Operations.context(MigrationContext.configure(connection)):
            revision.module.upgrade()

        columns = {
            "projects": {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(projects)")},
            "gacha_sets": {row[1] for row in connection.exec_driver_sql("PRAGMA table_info(gacha_sets)")},
        }
        assert "sort_order" in columns["gacha_sets"]
        assert "is_solo" in columns["projects"]
        assert connection.execute(sa.text("SELECT id, sort_order FROM gacha_sets ORDER BY sort_order")).all() == [
            (30, 1),
            (10, 2),
        ]
        assert connection.execute(sa.text("SELECT id, is_solo FROM projects")).all() == [(1, False)]


async def test_reorder_updates_owner_list_engine_and_public_order(
    client, db_session, test_user_token, test_project
):
    first = await _gacha(db_session, test_project.id, "first")
    second = await _gacha(db_session, test_project.id, "second")
    third = await _gacha(db_session, test_project.id, "third")
    wanted = [third.id, first.id, second.id]

    response = await client.put(
        ORDER_URL.format(project_id=test_project.id),
        json={"ids": wanted},
        headers=_headers(test_user_token),
    )
    assert response.status_code == status.HTTP_200_OK, response.text

    listed = (
        await client.get(
            f"/api/projects/{test_project.id}/gacha-sets",
            headers=_headers(test_user_token),
        )
    ).json()
    assert [item["id"] for item in listed["items"]] == wanted
    engine_sets = await get_project_gacha_sets(db_session, test_project.id)
    assert [item.id for item in engine_sets] == wanted
    public = (await client.get(f"/api/public/projects/{test_project.id}")).json()
    assert [item["id"] for item in public["sets"]] == wanted


async def _assert_reorder_status(client, db_session, token, project, ids, expected):
    response = await client.put(
        ORDER_URL.format(project_id=project.id),
        json={"ids": ids},
        headers=_headers(token),
    )
    assert response.status_code == expected, response.text


async def test_reorder_missing_id_returns_422(client, db_session, test_user_token, test_project):
    first = await _gacha(db_session, test_project.id, "first")
    await _gacha(db_session, test_project.id, "second")
    await _assert_reorder_status(
        client, db_session, test_user_token, test_project, [first.id], status.HTTP_422_UNPROCESSABLE_ENTITY
    )


async def test_reorder_duplicate_id_returns_422(client, db_session, test_user_token, test_project):
    first = await _gacha(db_session, test_project.id, "first")
    second = await _gacha(db_session, test_project.id, "second")
    await _assert_reorder_status(
        client,
        db_session,
        test_user_token,
        test_project,
        [first.id, first.id, second.id],
        status.HTTP_422_UNPROCESSABLE_ENTITY,
    )


async def test_reorder_extra_id_returns_422(client, db_session, test_user_token, test_project):
    first = await _gacha(db_session, test_project.id, "first")
    second = await _gacha(db_session, test_project.id, "second")
    await _assert_reorder_status(
        client,
        db_session,
        test_user_token,
        test_project,
        [first.id, second.id, first.id + second.id + 1000],
        status.HTTP_422_UNPROCESSABLE_ENTITY,
    )


async def test_import_move_solo_gacha_moves_history_points_and_pity(
    client, db_session, test_user_token, test_user, test_project, test_target
):
    solo_project = await _project(db_session, test_user.id, "solo", is_solo=True)
    solo_gacha = await _gacha(db_session, solo_project.id, "solo gacha")
    prize = await _prize(db_session, solo_gacha, "solo prize")
    history = await _history(db_session, solo_gacha, test_target, prize)

    response = await client.post(
        IMPORT_URL.format(project_id=test_project.id),
        json={"items": [{"gacha_set_id": solo_gacha.id, "mode": "move"}]},
        headers=_headers(test_user_token),
    )
    assert response.status_code == status.HTTP_200_OK, response.text

    moved = await db_session.get(GachaSet, solo_gacha.id)
    await db_session.refresh(moved)
    assert moved.project_id == test_project.id
    assert moved.status == GachaSetStatus.DRAFT.value
    assert (
        await db_session.scalar(select(GachaSet.id).where(GachaSet.project_id == solo_project.id))
    ) is None

    item = await db_session.get(GachaDrawItem, history.id)
    await db_session.refresh(item)
    draw = await db_session.get(GachaDraw, item.draw_id)
    await db_session.refresh(draw)
    assert item.gacha_set_id == test_project.id
    assert (item.count, item.pt_spent, item.is_pity) == (2, 420, True)
    assert draw.pt_total == 420
    assert await get_project_target_pt_totals(db_session, test_project.id) == {test_target.id: 420}
    summary = await get_target_gacha_summary(db_session, test_target.id)
    assert [(row["gacha_set_id"], row["total_rolls"], row["pity_count"]) for row in summary] == [
        (solo_gacha.id, 2, 1)
    ]


async def test_import_move_attached_gacha_returns_422(
    client, db_session, test_user_token, test_user, test_project
):
    source_project = await _project(db_session, test_user.id, "source event")
    attached = await _gacha(db_session, source_project.id, "attached gacha")

    response = await client.post(
        IMPORT_URL.format(project_id=test_project.id),
        json={"items": [{"gacha_set_id": attached.id, "mode": "move"}]},
        headers=_headers(test_user_token),
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    unchanged = await db_session.get(GachaSet, attached.id)
    await db_session.refresh(unchanged)
    assert unchanged.project_id == source_project.id


async def test_import_copy_preserves_source_and_imports_as_last_draft(
    client, db_session, test_user_token, test_user, test_project
):
    existing = await _gacha(db_session, test_project.id, "existing")
    source_project = await _project(db_session, test_user.id, "source event")
    source = await _gacha(db_session, source_project.id, "source gacha")

    response = await client.post(
        IMPORT_URL.format(project_id=test_project.id),
        json={"items": [{"gacha_set_id": source.id, "mode": "copy"}]},
        headers=_headers(test_user_token),
    )
    assert response.status_code == status.HTTP_200_OK, response.text
    await db_session.refresh(source)
    assert (source.project_id, source.status) == (
        source_project.id,
        GachaSetStatus.ACTIVE.value,
    )
    imported = await db_session.get(GachaSet, response.json()["gacha_sets"][0]["id"])
    assert imported.project_id == test_project.id
    assert imported.status == GachaSetStatus.DRAFT.value
    assert imported.sort_order == existing.sort_order + 1


async def test_import_copy_matches_existing_tags_and_reports_added_names(
    client, db_session, test_user_token, test_user, test_project
):
    destination = await _gacha(db_session, test_project.id, "destination")
    existing_ssr = await _tag(db_session, test_project, destination, "SSR", 1)
    source_project = await _project(db_session, test_user.id, "source event")
    source = await _gacha(db_session, source_project.id, "source gacha")
    source_ssr = await _tag(db_session, source_project, source, "SSR", 1)
    source_ur = await _tag(db_session, source_project, source, "UR", 2)
    await _prize(db_session, source, "ssr prize", tag=source_ssr)
    await _prize(db_session, source, "ur prize", tag=source_ur)

    response = await client.post(
        IMPORT_URL.format(project_id=test_project.id),
        json={"items": [{"gacha_set_id": source.id, "mode": "copy"}]},
        headers=_headers(test_user_token),
    )
    assert response.status_code == status.HTTP_200_OK, response.text
    assert response.json()["added_prize_tag_names"] == ["UR"]

    imported_id = response.json()["gacha_sets"][0]["id"]
    copied = (
        await db_session.execute(
            select(PrizeTag)
            .where(PrizeTag.gacha_set_id == imported_id)
            .order_by(PrizeTag.sort_order)
        )
    ).scalars().all()
    assert [tag.name for tag in copied] == ["SSR", "UR"]
    assert existing_ssr.id in {tag.id for tag in copied}
    assert source_ur.id not in {tag.id for tag in copied}


async def test_import_other_users_gacha_returns_404(
    client, db_session, test_user_token, test_other_project, test_project
):
    foreign = await _gacha(db_session, test_other_project.id, "foreign gacha")

    response = await client.post(
        IMPORT_URL.format(project_id=test_project.id),
        json={"items": [{"gacha_set_id": foreign.id, "mode": "copy"}]},
        headers=_headers(test_user_token),
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND, response.text
    unchanged = await db_session.get(GachaSet, foreign.id)
    await db_session.refresh(unchanged)
    assert unchanged.project_id == test_other_project.id


async def test_import_unknown_mode_returns_422(client, db_session, test_user_token, test_project):
    gacha = await _gacha(db_session, test_project.id, "gacha")

    response = await client.post(
        IMPORT_URL.format(project_id=test_project.id),
        json={"items": [{"gacha_set_id": gacha.id, "mode": "rename"}]},
        headers=_headers(test_user_token),
    )
    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
