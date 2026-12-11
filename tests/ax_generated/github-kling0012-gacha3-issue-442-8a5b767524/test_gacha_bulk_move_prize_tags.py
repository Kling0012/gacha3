"""ガチャをまとめて別のイベントへ移したときのレアリティ（PrizeTag）の付け替え。"""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gacha import GachaPrize, GachaRoll, GachaSet, GachaSetStatus
from app.models.prize_tag import PrizeTag
from app.models.project import Project, ProjectStatus
from app.models.target import Target
from app.models.user import User


async def make_destination_project(db: AsyncSession, user: User) -> Project:
    project = Project(name="移動先のイベント", created_by=user.id, status=ProjectStatus.ACTIVE.value)
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return project


async def make_tagged_gacha_set(
    db: AsyncSession, project_id: int, set_name: str, tag_names: list[str]
) -> tuple[GachaSet, list[PrizeTag], GachaPrize]:
    gacha_set = GachaSet(project_id=project_id, name=set_name, status=GachaSetStatus.ACTIVE.value)
    db.add(gacha_set)
    await db.flush()
    tags = []
    for sort_order, tag_name in enumerate(tag_names):
        tag = PrizeTag(
            project_id=project_id,
            gacha_set_id=gacha_set.id,
            name=tag_name,
            color="#3B82F6",
            probability=10.0,
            sort_order=sort_order,
        )
        db.add(tag)
        tags.append(tag)
    await db.flush()
    prize = GachaPrize(
        gacha_set_id=gacha_set.id,
        name=f"{set_name} の景品",
        weight=1,
        is_lose=False,
        tag_id=tags[0].id,
    )
    db.add(prize)
    await db.commit()
    return gacha_set, tags, prize


async def add_roll(db: AsyncSession, gacha_set: GachaSet, prize: GachaPrize, code: str) -> None:
    target = Target(
        project_id=gacha_set.project_id,
        name="example-target",
        dl_token=f"example-token-{code}",
        short_code=code,
    )
    db.add(target)
    await db.flush()
    db.add(
        GachaRoll(
            gacha_set_id=gacha_set.id,
            target_id=target.id,
            gacha_prize_id=prize.id,
            roll_number=1,
            rolled_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
    )
    await db.commit()


async def bulk_move(client, token, source_id: int, ids: list[int], destination_id: int):
    return await client.post(
        f"/api/projects/{source_id}/gacha-sets/bulk",
        json={"ids": ids, "action": "move", "to_project_id": destination_id},
        headers={"Authorization": f"Bearer {token}"},
    )


async def list_tag_names(client, token, project_id: int, gacha_set_id: int) -> list[str]:
    response = await client.get(
        f"/api/projects/{project_id}/tags?gacha_set_id={gacha_set_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    return [tag["name"] for tag in response.json()["items"]]


async def test_gacha_set_bulk_move_lists_tags_of_moved_sets_at_destination(
    client, db_session, test_user, test_user_token, test_project
):
    destination = await make_destination_project(db_session, test_user)
    moved_a, _, _ = await make_tagged_gacha_set(db_session, test_project.id, "移すA", ["N", "SR"])
    moved_b, _, _ = await make_tagged_gacha_set(db_session, test_project.id, "移すB", ["SSR"])

    response = await bulk_move(client, test_user_token, test_project.id, [moved_a.id, moved_b.id], destination.id)

    assert response.status_code == 200
    assert await list_tag_names(client, test_user_token, destination.id, moved_a.id) == ["N", "SR"]
    assert await list_tag_names(client, test_user_token, destination.id, moved_b.id) == ["SSR"]


async def test_gacha_set_bulk_move_keeps_tags_after_source_project_deleted(
    client, db_session, test_user, test_user_token, test_project
):
    destination = await make_destination_project(db_session, test_user)
    moved, tags, prize = await make_tagged_gacha_set(db_session, test_project.id, "移す", ["SR"])
    source_id, destination_id, tag_id, prize_id = test_project.id, destination.id, tags[0].id, prize.id
    await bulk_move(client, test_user_token, source_id, [moved.id], destination_id)

    response = await client.delete(f"/api/projects/{source_id}", headers={"Authorization": f"Bearer {test_user_token}"})

    assert response.status_code == 204
    tag = (await db_session.execute(select(PrizeTag).where(PrizeTag.id == tag_id))).scalar_one_or_none()
    assert tag is not None
    assert tag.project_id == destination_id
    prize_row = (await db_session.execute(select(GachaPrize).where(GachaPrize.id == prize_id))).scalar_one_or_none()
    assert prize_row is not None
    assert prize_row.tag_id == tag_id
    assert await list_tag_names(client, test_user_token, destination_id, moved.id) == ["SR"]


async def test_gacha_set_bulk_move_allows_tag_update_at_destination(
    client, db_session, test_user, test_user_token, test_project
):
    destination = await make_destination_project(db_session, test_user)
    moved, tags, _ = await make_tagged_gacha_set(db_session, test_project.id, "移す", ["SR"])
    await bulk_move(client, test_user_token, test_project.id, [moved.id], destination.id)

    response = await client.patch(
        f"/api/projects/{destination.id}/tags/{tags[0].id}",
        json={"name": "SSR"},
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 200
    assert response.json()["name"] == "SSR"
    assert response.json()["project_id"] == destination.id


async def test_gacha_set_bulk_move_allows_tag_delete_at_destination(
    client, db_session, test_user, test_user_token, test_project
):
    destination = await make_destination_project(db_session, test_user)
    moved, tags, prize = await make_tagged_gacha_set(db_session, test_project.id, "移す", ["SR"])
    await bulk_move(client, test_user_token, test_project.id, [moved.id], destination.id)
    tag_id, prize_id = tags[0].id, prize.id

    response = await client.delete(
        f"/api/projects/{destination.id}/tags/{tag_id}",
        headers={"Authorization": f"Bearer {test_user_token}"},
    )

    assert response.status_code == 204
    assert (await db_session.execute(select(PrizeTag).where(PrizeTag.id == tag_id))).scalar_one_or_none() is None
    prize_row = (await db_session.execute(select(GachaPrize).where(GachaPrize.id == prize_id))).scalar_one_or_none()
    assert prize_row.tag_id is None


async def test_gacha_set_bulk_move_keeps_tags_of_skipped_set_in_source(
    client, db_session, test_user, test_user_token, test_project
):
    destination = await make_destination_project(db_session, test_user)
    moved, _, _ = await make_tagged_gacha_set(db_session, test_project.id, "移す", ["SR"])
    skipped, _, skipped_prize = await make_tagged_gacha_set(db_session, test_project.id, "残す", ["SSR"])
    await add_roll(db_session, skipped, skipped_prize, "skip01")

    response = await bulk_move(
        client, test_user_token, test_project.id, [moved.id, skipped.id], destination.id
    )

    assert response.status_code == 200
    assert response.json()["processed"] == [moved.id]
    assert response.json()["skipped"] == [skipped.id]
    assert await list_tag_names(client, test_user_token, test_project.id, skipped.id) == ["SSR"]
    assert await list_tag_names(client, test_user_token, destination.id, moved.id) == ["SR"]


async def test_gacha_set_bulk_move_keeps_tags_of_unrequested_set_in_source(
    client, db_session, test_user, test_user_token, test_project
):
    destination = await make_destination_project(db_session, test_user)
    moved, _, _ = await make_tagged_gacha_set(db_session, test_project.id, "移す", ["SR"])
    stays, _, _ = await make_tagged_gacha_set(db_session, test_project.id, "残す", ["SSR"])

    response = await bulk_move(client, test_user_token, test_project.id, [moved.id], destination.id)

    assert response.status_code == 200
    assert await list_tag_names(client, test_user_token, test_project.id, stays.id) == ["SSR"]
    assert await list_tag_names(client, test_user_token, destination.id, moved.id) == ["SR"]


async def test_gacha_set_bulk_move_keeps_event_level_tags_in_source(
    client, db_session, test_user, test_user_token, test_project
):
    destination = await make_destination_project(db_session, test_user)
    event_tag = PrizeTag(project_id=test_project.id, gacha_set_id=None, name="イベントの残り", sort_order=0)
    db_session.add(event_tag)
    await db_session.commit()
    moved, _, _ = await make_tagged_gacha_set(db_session, test_project.id, "移す", ["SR"])

    response = await bulk_move(client, test_user_token, test_project.id, [moved.id], destination.id)

    assert response.status_code == 200
    assert (await db_session.execute(select(PrizeTag).where(PrizeTag.id == event_tag.id))).scalar_one().project_id == test_project.id
    assert await list_tag_names(client, test_user_token, destination.id, moved.id) == ["SR"]


async def test_gacha_set_bulk_move_stops_listing_moved_tags_at_source(
    client, db_session, test_user, test_user_token, test_project
):
    destination = await make_destination_project(db_session, test_user)
    moved, _, _ = await make_tagged_gacha_set(db_session, test_project.id, "移す", ["SR"])

    response = await bulk_move(client, test_user_token, test_project.id, [moved.id], destination.id)

    assert response.status_code == 200
    assert await list_tag_names(client, test_user_token, test_project.id, moved.id) == []
