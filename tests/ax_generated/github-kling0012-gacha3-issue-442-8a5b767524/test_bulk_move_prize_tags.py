"""まとめて別のイベントへ移したガチャのレアリティ（PrizeTag）も移す（#442）。

移動は GachaSet.project_id だけでなく、そのガチャの PrizeTag.project_id も移す先へ付け替える。
移さなかったガチャのレアリティや、レアリティの id・色・確率・並びは変えない。
"""
from app.models.prize_tag import PrizeTag


def _h(token):
    return {"Authorization": f"Bearer {token}"}


async def _event(client, h, name):
    r = await client.post("/api/projects", json={"name": name}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _set(client, h, pid, name, tags, probability_mode="weight"):
    r = await client.post(
        f"/api/projects/{pid}/gacha-sets",
        json={"name": name, "draw_mode": "repeatable", "probability_mode": probability_mode, "tags": tags},
        headers=h,
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def _tags(client, h, pid, sid=None):
    q = f"?gacha_set_id={sid}" if sid is not None else ""
    r = await client.get(f"/api/projects/{pid}/tags{q}", headers=h)
    assert r.status_code == 200, r.text
    return {t["name"]: t for t in r.json()["items"]}


async def _move(client, h, pid, ids, to_pid):
    return await client.post(
        f"/api/projects/{pid}/gacha-sets/bulk",
        json={"ids": ids, "action": "move", "to_project_id": to_pid},
        headers=h,
    )


async def test_bulk_move_moves_every_processed_sets_tags_to_destination(client, test_user_token):
    h = _h(test_user_token)
    src = await _event(client, h, "元のイベント")
    dst = await _event(client, h, "移す先")
    a = await _set(client, h, src, "A", [{"name": "SSR", "color": "#f59e0b", "sort_order": 2}])
    b = await _set(client, h, src, "B", [{"name": "N", "color": "#64748b", "sort_order": 1}])

    r = await _move(client, h, src, [a, b], dst)

    assert r.status_code == 200, r.text
    assert r.json()["processed"] == [a, b]
    assert set(await _tags(client, h, dst, a)) == {"SSR"}
    assert set(await _tags(client, h, dst, b)) == {"N"}


async def test_bulk_move_tags_are_listed_without_set_filter_in_destination(client, test_user_token):
    h = _h(test_user_token)
    src = await _event(client, h, "元のイベント")
    dst = await _event(client, h, "移す先")
    a = await _set(client, h, src, "A", [{"name": "SR", "color": "#a855f7", "sort_order": 3}])

    assert (await _move(client, h, src, [a], dst)).status_code == 200

    assert set(await _tags(client, h, dst)) == {"SR"}


async def test_bulk_move_removes_moved_tags_from_source_listing(client, test_user_token):
    h = _h(test_user_token)
    src = await _event(client, h, "元のイベント")
    dst = await _event(client, h, "移す先")
    a = await _set(client, h, src, "A", [{"name": "UR", "sort_order": 4}])

    assert (await _move(client, h, src, [a], dst)).status_code == 200

    assert await _tags(client, h, src, a) == {}


async def test_bulk_move_does_not_move_unprocessed_sets_tags(client, test_user_token):
    h = _h(test_user_token)
    src = await _event(client, h, "元のイベント")
    dst = await _event(client, h, "移す先")
    a = await _set(client, h, src, "A", [{"name": "SSR", "sort_order": 2}])
    b = await _set(client, h, src, "B", [{"name": "R", "color": "#3b82f6", "sort_order": 1}])

    assert (await _move(client, h, src, [a], dst)).status_code == 200

    assert set(await _tags(client, h, dst, a)) == {"SSR"}
    assert set(await _tags(client, h, src, b)) == {"R"}
    assert await _tags(client, h, dst, b) == {}


async def test_bulk_move_preserves_tag_id_color_probability_and_order(client, test_user_token, db_session):
    h = _h(test_user_token)
    src = await _event(client, h, "元のイベント")
    dst = await _event(client, h, "移す先")
    a = await _set(client, h, src, "A", [{"name": "LR", "color": "#ec4899", "probability": 12.5, "sort_order": 7}])
    before = (await _tags(client, h, src, a))["LR"]

    assert (await _move(client, h, src, [a], dst)).status_code == 200

    after = (await _tags(client, h, dst, a))["LR"]
    assert (after["id"], after["color"], after["probability"], after["sort_order"]) == (
        before["id"], "#ec4899", 12.5, 7,
    )
    row = await db_session.get(PrizeTag, after["id"])
    assert row.project_id == dst


async def test_bulk_move_allows_tag_update_in_destination(client, test_user_token):
    h = _h(test_user_token)
    src = await _event(client, h, "元のイベント")
    dst = await _event(client, h, "移す先")
    a = await _set(client, h, src, "A", [{"name": "SSR", "color": "#f59e0b", "sort_order": 2}])
    tag_id = (await _tags(client, h, src, a))["SSR"]["id"]
    assert (await _move(client, h, src, [a], dst)).status_code == 200

    r = await client.patch(f"/api/projects/{dst}/tags/{tag_id}", json={"name": "UR", "color": "#ef4444"}, headers=h)

    assert r.status_code == 200, r.text
    assert set(await _tags(client, h, dst, a)) == {"UR"}


async def test_bulk_move_allows_tag_delete_in_destination(client, test_user_token):
    h = _h(test_user_token)
    src = await _event(client, h, "元のイベント")
    dst = await _event(client, h, "移す先")
    a = await _set(client, h, src, "A", [{"name": "N", "sort_order": 1}])
    tag_id = (await _tags(client, h, src, a))["N"]["id"]
    assert (await _move(client, h, src, [a], dst)).status_code == 200

    r = await client.delete(f"/api/projects/{dst}/tags/{tag_id}", headers=h)

    assert r.status_code == 204, r.text
    assert await _tags(client, h, dst, a) == {}


async def test_bulk_move_makes_same_name_tag_a_duplicate_in_destination(client, test_user_token):
    h = _h(test_user_token)
    src = await _event(client, h, "元のイベント")
    dst = await _event(client, h, "移す先")
    a = await _set(client, h, src, "A", [{"name": "SSR", "sort_order": 2}])
    assert (await _move(client, h, src, [a], dst)).status_code == 200
    assert set(await _tags(client, h, dst, a)) == {"SSR"}

    r = await client.post(
        f"/api/projects/{dst}/tags",
        json={"name": "SSR", "sort_order": 3, "gacha_set_id": a},
        headers=h,
    )

    assert r.status_code == 400, r.text


async def test_delete_source_event_keeps_moved_set_tags(client, test_user_token):
    h = _h(test_user_token)
    src = await _event(client, h, "元のイベント")
    dst = await _event(client, h, "移す先")
    a = await _set(client, h, src, "A", [{"name": "SSR", "color": "#f59e0b", "sort_order": 2}])
    assert (await _move(client, h, src, [a], dst)).status_code == 200

    r = await client.delete(f"/api/projects/{src}", headers=h)

    assert r.status_code == 204, r.text
    assert set(await _tags(client, h, dst, a)) == {"SSR"}


async def test_delete_source_event_keeps_moved_fixed_probability_set_valid(client, test_user_token):
    h = _h(test_user_token)
    src = await _event(client, h, "元のイベント")
    dst = await _event(client, h, "移す先")
    a = await _set(
        client, h, src, "固定確率",
        [{"name": "SSR", "probability": 100.0, "sort_order": 1}],
        probability_mode="fixed",
    )
    tag_id = (await _tags(client, h, src, a))["SSR"]["id"]
    r = await client.post(
        f"/api/projects/{src}/gacha-sets/{a}/prizes",
        json={"name": "当たり", "weight": 1, "tag_id": tag_id},
        headers=h,
    )
    assert r.status_code == 201, r.text
    assert (await _move(client, h, src, [a], dst)).status_code == 200
    assert (await client.delete(f"/api/projects/{src}", headers=h)).status_code == 204

    validation = await client.get(f"/api/projects/{dst}/gacha-sets/{a}/validate-probability", headers=h)

    assert validation.status_code == 200, validation.text
    body = validation.json()
    assert body["is_valid"] is True, body
    assert not any("タグID" in error and "見つかりません" in error for error in body["errors"]), body
