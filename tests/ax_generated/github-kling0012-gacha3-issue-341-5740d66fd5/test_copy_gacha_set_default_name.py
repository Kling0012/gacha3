"""ガチャ設定を複製したときの既定名の振る舞い。"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.services.gacha_engine import copy_gacha_set, create_gacha_set


async def test_copy_gacha_set_without_name_uses_copy_suffix_without_parentheses(
    db_session: AsyncSession,
    test_project: Project,
) -> None:
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="B",
    )

    copied_gacha_set = await copy_gacha_set(
        db=db_session,
        source_set_id=gacha_set.id,
    )

    assert copied_gacha_set.name == "B のコピー"


async def test_copy_gacha_set_keeps_existing_source_name(
    db_session: AsyncSession,
    test_project: Project,
) -> None:
    gacha_set = await create_gacha_set(
        db=db_session,
        project_id=test_project.id,
        name="B",
    )

    await copy_gacha_set(
        db=db_session,
        source_set_id=gacha_set.id,
    )

    assert gacha_set.name == "B"

