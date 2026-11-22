import ast
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base
from app.models.gacha import GachaRoll


ROLL_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/roll"
TEST_ROLL_PATH = "/api/projects/{project_id}/gacha-sets/{gacha_set_id}/test-roll"


def _foreign_key_targets(table) -> set[tuple[str, str]]:
    return {
        (foreign_key.column.table.name, foreign_key.column.name)
        for foreign_key in table.foreign_keys
    }


def _gacha_draws_table():
    table = Base.metadata.tables.get("gacha_draws")
    assert table is not None
    return table


async def _request_roll(
    client,
    token: str,
    project_id: int,
    gacha_set_id: int,
    target_id: int,
    *,
    test_mode: bool = False,
    payload: dict | None = None,
):
    path_template = TEST_ROLL_PATH if test_mode else ROLL_PATH
    return await client.post(
        path_template.format(project_id=project_id, gacha_set_id=gacha_set_id),
        json={"target_id": target_id, **(payload or {})},
        headers={"Authorization": f"Bearer {token}"},
    )


async def _count_draws(db_session: AsyncSession, gacha_set_id: int) -> int:
    table = _gacha_draws_table()
    return await db_session.scalar(
        select(func.count())
        .select_from(table)
        .where(table.c.gacha_set_id == gacha_set_id)
    )


async def _select_rolls(db_session: AsyncSession, gacha_set_id: int) -> list[GachaRoll]:
    # 1 回の引きを 1 行にまとめた（2026-11-22）後は、古い形・新しい形の両方の 1 連を roll_store で読む
    from app.services import roll_store
    return await roll_store.rolls_for(db_session, gacha_set_ids=[gacha_set_id])


def test_gacha_draws_metadata_links_set_and_target():
    draws = _gacha_draws_table()

    assert _foreign_key_targets(draws) >= {("gacha_sets", "id"), ("targets", "id")}


def test_gacha_rolls_metadata_adds_nullable_draw_foreign_key():
    rolls = Base.metadata.tables["gacha_rolls"]

    assert "draw_id" in rolls.columns
    assert rolls.columns["draw_id"].nullable is True
    assert ("gacha_draws", "id") in _foreign_key_targets(rolls)


def test_migration_declares_draws_table_and_roll_draw_column():
    backend_path = Path(__file__).resolve().parents[3] / "backend"
    config = Config(str(backend_path / "alembic.ini"))
    config.set_main_option("script_location", str(backend_path / "alembic"))
    revisions = list(ScriptDirectory.from_config(config).walk_revisions())
    sources = [Path(revision.path).read_text() for revision in revisions]

    def has_operation(operation_name: str, argument: str) -> bool:
        for source in sources:
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                function = node.func
                if (
                    not isinstance(function, ast.Attribute)
                    or function.attr != operation_name
                    or not isinstance(function.value, ast.Name)
                    or function.value.id != "op"
                ):
                    continue
                if node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value == argument:
                    return True
        return False

    assert has_operation("create_table", "gacha_draws")
    assert has_operation("add_column", "gacha_rolls")
    assert any('"draw_id"' in source or "'draw_id'" in source for source in sources)


async def test_count_roll_response_returns_draw_id(
    client,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        test_gacha_set_with_prizes.id,
        test_target.id,
        payload={"count": 3},
    )

    assert response.status_code == 200
    assert response.json()["draw_id"] is not None


async def test_count_roll_creates_one_draw_record(
    client,
    db_session,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        test_gacha_set_with_prizes.id,
        test_target.id,
        payload={"count": 3},
    )
    draw_id = response.json()["draw_id"]
    draws = _gacha_draws_table()
    result = await db_session.execute(
        select(draws).where(draws.c.gacha_set_id == test_gacha_set_with_prizes.id)
    )
    draw_rows = list(result.mappings())

    assert len(draw_rows) == 1
    assert draw_rows[0]["id"] == draw_id


async def test_count_roll_links_all_rolls_to_same_draw(
    client,
    db_session,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        test_gacha_set_with_prizes.id,
        test_target.id,
        payload={"count": 3},
    )
    rolls = await _select_rolls(db_session, test_gacha_set_with_prizes.id)

    assert [roll.draw_id for roll in rolls] == [response.json()["draw_id"]] * 3


async def test_separate_count_rolls_use_separate_draw_records(
    client,
    db_session,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    first = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        test_gacha_set_with_prizes.id,
        test_target.id,
        payload={"count": 1},
    )
    second = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        test_gacha_set_with_prizes.id,
        test_target.id,
        payload={"count": 2},
    )
    draws = _gacha_draws_table()
    result = await db_session.execute(
        select(draws.c.id)
        .where(draws.c.gacha_set_id == test_gacha_set_with_prizes.id)
        .order_by(draws.c.id)
    )
    draw_ids = [row[0] for row in result.fetchall()]

    assert draw_ids == [first.json()["draw_id"], second.json()["draw_id"]]
    assert draw_ids[0] != draw_ids[1]


async def test_pt_roll_leaves_draw_link_empty(
    client,
    db_session,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    _gacha_draws_table()
    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        test_gacha_set_with_prizes.id,
        test_target.id,
        payload={"pt": 3},
    )
    rolls = await _select_rolls(db_session, test_gacha_set_with_prizes.id)

    assert response.status_code == 200
    assert response.json()["draw_id"] is None
    # 応答の draw_id は今までどおり空。記録は 1 回の引き 1 行で持つので、中では引きの行がある（2026-11-22）
    assert len(rolls) == 3
    # 新しい形では「legacy の pt の口」の引きも 1 行持つ（累計の数え方は前と同じ、応答の draw_id は空のまま）
    assert await _count_draws(db_session, test_gacha_set_with_prizes.id) == 1


async def test_test_roll_writes_neither_rolls_nor_draws(
    client,
    db_session,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    _gacha_draws_table()
    rolls_before = len(await _select_rolls(db_session, test_gacha_set_with_prizes.id))
    draws_before = await _count_draws(db_session, test_gacha_set_with_prizes.id)
    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        test_gacha_set_with_prizes.id,
        test_target.id,
        test_mode=True,
        payload={"count": 3},
    )

    assert response.status_code == 200
    assert response.json()["draw_id"] is None
    assert len(await _select_rolls(db_session, test_gacha_set_with_prizes.id)) == rolls_before
    assert await _count_draws(db_session, test_gacha_set_with_prizes.id) == draws_before


async def test_existing_roll_without_draw_id_stays_null(
    db_session,
    test_gacha_set_with_prizes,
    test_target,
):
    roll = GachaRoll(
        gacha_set_id=test_gacha_set_with_prizes.id,
        target_id=test_target.id,
        gacha_prize_id=test_gacha_set_with_prizes.prizes[0].id,
        roll_number=1,
    )
    db_session.add(roll)
    await db_session.commit()
    await db_session.refresh(roll)

    assert roll.draw_id is None


async def test_count_roll_response_keeps_existing_fields(
    client,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await _request_roll(
        client,
        test_user_token,
        test_project.id,
        test_gacha_set_with_prizes.id,
        test_target.id,
        payload={"count": 1},
    )
    data = response.json()

    assert response.status_code == 200
    assert {
        "target_id",
        "target_name",
        "gacha_set_id",
        "gacha_set_name",
        "draw_mode",
        "total_rolls",
        "items",  # 2026-11-22 軽量化: 既定は景品ごとのまとめ。1 連 1 個の results は ?detail=rolls の時だけ
        "summary",
    } <= data.keys()
    detail = await client.post(
        ROLL_PATH.format(project_id=test_project.id, gacha_set_id=test_gacha_set_with_prizes.id) + "?detail=rolls",
        json={"target_id": test_target.id, "count": 1},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )
    assert detail.status_code == 200 and len(detail.json()["results"]) == 1
