from datetime import datetime, timezone

from app.models.gacha import GachaPrize, GachaRoll, GachaSet
from app.models.listener import Listener, ListenerPtEntry
from app.models.target import Target
from app.services.names import name_key
from sqlalchemy import select


def _listener(owner_id, name, suffix):
    return Listener(
        owner_id=owner_id,
        name=name,
        name_key=name_key(name),
        dl_token=f"example-token-{suffix}",
        short_code=suffix[:16],
    )


def _target(project_id, listener, suffix):
    return Target(
        project_id=project_id,
        name=listener.name,
        listener_id=listener.id,
        dl_token=f"example-token-{suffix}-target",
        short_code=suffix[:16],
    )


async def test_listeners_search_sort_filter_and_paginate_own_listeners(
    client,
    db_session,
    test_project,
    test_other_project,
    test_user,
    test_other_user,
    test_user_token,
    auth_headers,
):
    alice = _listener(test_user.id, "Search Alice", "search-a")
    bob = _listener(test_user.id, "Search Bob", "search-b")
    carol = _listener(test_user.id, "Search Carol", "search-c")
    foreign = _listener(test_other_user.id, "Search Foreign", "search-f")
    db_session.add_all([alice, bob, carol, foreign])
    await db_session.flush()
    gacha_set = GachaSet(project_id=test_project.id, name="draws", status="active")
    db_session.add(gacha_set)
    await db_session.flush()
    prize = GachaPrize(gacha_set_id=gacha_set.id, name="example-prize", weight=1, is_lose=True)
    db_session.add(prize)
    await db_session.flush()
    alice_target = _target(test_project.id, alice, "alice")
    bob_target = _target(test_project.id, bob, "bob")
    carol_target = _target(test_other_project.id, carol, "carol")
    db_session.add_all([alice_target, bob_target, carol_target])
    await db_session.flush()
    db_session.add_all(
        [
            GachaRoll(
                gacha_set_id=gacha_set.id,
                target_id=alice_target.id,
                gacha_prize_id=prize.id,
                roll_number=2,
                rolled_at=datetime(2026, 1, 3, tzinfo=timezone.utc),
            ),
            GachaRoll(
                gacha_set_id=gacha_set.id,
                target_id=bob_target.id,
                gacha_prize_id=prize.id,
                roll_number=1,
                rolled_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
            ),
        ]
    )
    await db_session.commit()

    response = await client.get(
        "/api/listeners",
        params={"q": "Search", "project_id": test_project.id, "sort": "last_drawn", "page": 1, "page_size": 2},
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert [item["name"] for item in body["items"]] == ["Search Alice", "Search Bob"]
    assert body["items"][0]["last_drawn_at"] is not None
    assert foreign.id not in {item["id"] for item in body["items"]}


async def test_listener_bulk_archive_marks_selected_people_archived(
    client, db_session, test_user, test_other_user, test_user_token, auth_headers
):
    first = _listener(test_user.id, "Archive First", "archive-a")
    second = _listener(test_user.id, "Archive Second", "archive-b")
    foreign = _listener(test_other_user.id, "Archive Foreign", "archive-f")
    db_session.add_all([first, second, foreign])
    await db_session.commit()

    response = await client.post(
        "/api/listeners/bulk-archive", json={"ids": [first.id]}, headers=auth_headers(test_user_token)
    )

    assert response.status_code == 200
    await db_session.refresh(first)
    await db_session.refresh(second)
    await db_session.refresh(foreign)
    assert first.is_archived is True
    assert first.archived_at is not None
    assert second.is_archived is False
    assert foreign.is_archived is False


async def test_pt_bulk_accepts_listener_ids_and_records_points(
    client, db_session, test_user, test_other_user, test_user_token, auth_headers
):
    first = _listener(test_user.id, "Bulk First", "ptbulk-a")
    second = _listener(test_user.id, "Bulk Second", "ptbulk-b")
    foreign = _listener(test_other_user.id, "Bulk Foreign", "ptbulk-f")
    db_session.add_all([first, second, foreign])
    await db_session.commit()

    response = await client.post(
        "/api/listeners/pt-bulk",
        json={
            "listener_ids": [first.id, second.id],
            "pt": 10,
            "occurred_at": "2026-01-02T10:00:00Z",
            "memo": "example-memo",
        },
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == 200
    entries = (await db_session.scalars(select(ListenerPtEntry))).all()
    assert {entry.listener_id for entry in entries} == {first.id, second.id}
    assert all(entry.pt == 10 for entry in entries)
    assert all(entry.memo == "example-memo" for entry in entries)


async def test_all_pt_entries_filter_by_date_and_total_only_own_records(
    client, db_session, test_user, test_other_user, test_user_token, auth_headers
):
    db_session.add_all(
        [
            ListenerPtEntry(
                listener_id=1, owner_id=test_user.id, occurred_at=datetime(2026, 1, 2, tzinfo=timezone.utc), pt=5
            ),
            ListenerPtEntry(
                listener_id=2, owner_id=test_user.id, occurred_at=datetime(2026, 1, 8, tzinfo=timezone.utc), pt=-2
            ),
            ListenerPtEntry(
                listener_id=3, owner_id=test_user.id, occurred_at=datetime(2026, 2, 1, tzinfo=timezone.utc), pt=7
            ),
            ListenerPtEntry(
                listener_id=4,
                owner_id=test_other_user.id,
                occurred_at=datetime(2026, 1, 3, tzinfo=timezone.utc),
                pt=-99,
            ),
        ]
    )
    await db_session.commit()

    response = await client.get(
        "/api/pt-entries",
        params={"date_from": "2026-01-01", "date_to": "2026-01-31"},
        headers=auth_headers(test_user_token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_added"] == 5
    assert body["total_used"] == 2
    assert len(body["items"]) == 2
