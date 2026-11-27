"""全イベントまとめた抽選履歴 API の受け入れテスト。"""
from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.models.gacha import GachaDraw, GachaDrawItem

GLOBAL_URL = "/api/gacha-history/draws"
LEGACY_ROW_KEYS = {
    "key", "draw_ref", "at", "target_id", "target_name", "target_archived",
    "gacha_set_id", "gacha_set_name", "rolls", "draw_rolls", "pt",
    "balance_used", "voided", "items",
}


@pytest.fixture(autouse=True)
def no_rate_limit(monkeypatch):
    from app.middleware import rate_limit as rl

    async def allow(*args, **kwargs):
        return None

    monkeypatch.setattr(rl, "check_rate_limit", allow)


async def _project(client, headers, name):
    response = await client.post("/api/projects", json={"name": name}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _project_with_gacha(client, headers, project_name, gacha_name):
    project_id = await _project(client, headers, project_name)
    response = await client.post(
        f"/api/projects/{project_id}/gacha-sets",
        json={"name": gacha_name, "draw_mode": "repeatable", "probability_mode": "weight", "pt_per_roll": 100},
        headers=headers,
    )
    assert response.status_code in (200, 201), response.text
    gacha_id = response.json()["id"]

    response = await client.post(
        f"/api/projects/{project_id}/gacha-sets/{gacha_id}/prizes",
        json={"name": f"{gacha_name}の景品", "weight": 1, "is_lose": True},
        headers=headers,
    )
    assert response.status_code in (200, 201), response.text
    response = await client.post(f"/api/projects/{project_id}/gacha-sets/{gacha_id}/activate", headers=headers)
    assert response.status_code == 200, response.text
    return project_id, gacha_id


async def _target(client, headers, project_id, name, listener_id=None):
    payload = {"name": name}
    if listener_id is not None:
        payload["listener_id"] = listener_id
    response = await client.post(f"/api/projects/{project_id}/targets", json=payload, headers=headers)
    assert response.status_code in (200, 201), response.text
    return response.json()


async def _draw(client, headers, project_id, gacha_id, target_id, count):
    response = await client.post(
        f"/api/projects/{project_id}/gacha-sets/{gacha_id}/roll",
        json={"target_id": target_id, "count": count},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


async def _draws(client, headers, **query):
    return await client.get(GLOBAL_URL, params=query, headers=headers)


async def _set_draw_times(db_session, times):
    result = await db_session.execute(select(GachaDrawItem).where(GachaDrawItem.draw_id.in_(times)))
    for row in result.scalars():
        row.created_at = times[row.draw_id]
        draw = await db_session.get(GachaDraw, row.draw_id)
        draw.created_at = times[row.draw_id]
    await db_session.commit()


async def test_global_draws_merges_projects_newest_first_with_project_fields(
    client, db_session, test_user_token
):
    headers = {"Authorization": f"Bearer {test_user_token}"}
    first_id, first_gacha = await _project_with_gacha(client, headers, "1月のイベント", "ガチャA")
    second_id, second_gacha = await _project_with_gacha(client, headers, "2月のイベント", "ガチャB")
    first_target = await _target(client, headers, first_id, "さくら")
    second_target = await _target(client, headers, second_id, "ゆき")
    older = await _draw(client, headers, first_id, first_gacha, first_target["id"], 1)
    newer = await _draw(client, headers, second_id, second_gacha, second_target["id"], 2)
    await _set_draw_times(db_session, {
        older["draw_id"]: datetime(2026, 1, 1, 12, tzinfo=timezone.utc),
        newer["draw_id"]: datetime(2026, 2, 1, 12, tzinfo=timezone.utc),
    })

    response = await _draws(client, headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert [row["key"] for row in body["items"]] == [f"d{newer['draw_id']}", f"d{older['draw_id']}"]
    assert body["items"][0]["project_id"] == second_id
    assert body["items"][0]["project_name"] == "2月のイベント"
    assert body["items"][1]["project_id"] == first_id
    assert body["items"][1]["project_name"] == "1月のイベント"


async def test_global_draws_excludes_archived_projects(client, test_user_token):
    headers = {"Authorization": f"Bearer {test_user_token}"}
    active_id, active_gacha = await _project_with_gacha(client, headers, "現行", "現行ガチャ")
    archived_id, archived_gacha = await _project_with_gacha(client, headers, "終了", "終了ガチャ")
    active_target = await _target(client, headers, active_id, "現行の人")
    archived_target = await _target(client, headers, archived_id, "終了の人")
    await _draw(client, headers, active_id, active_gacha, active_target["id"], 1)
    archived = await _draw(client, headers, archived_id, archived_gacha, archived_target["id"], 1)
    assert (await client.post(f"/api/projects/{archived_id}/archive", headers=headers)).status_code == 200

    response = await _draws(client, headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["project_id"] == active_id
    assert f"d{archived['draw_id']}" not in {row["key"] for row in body["items"]}


async def test_project_filter_limits_global_draws_to_one_project(client, test_user_token):
    headers = {"Authorization": f"Bearer {test_user_token}"}
    first_id, first_gacha = await _project_with_gacha(client, headers, "イベント1", "ガチャ1")
    second_id, second_gacha = await _project_with_gacha(client, headers, "イベント2", "ガチャ2")
    first_target = await _target(client, headers, first_id, "一人目")
    second_target = await _target(client, headers, second_id, "二人目")
    first = await _draw(client, headers, first_id, first_gacha, first_target["id"], 1)
    second = await _draw(client, headers, second_id, second_gacha, second_target["id"], 1)

    response = await _draws(client, headers, project_id=second_id)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 1
    assert [row["key"] for row in body["items"]] == [f"d{second['draw_id']}"]
    assert f"d{first['draw_id']}" not in {row["key"] for row in body["items"]}


async def test_listener_filter_collects_draws_across_projects(client, test_user_token):
    headers = {"Authorization": f"Bearer {test_user_token}"}
    first_id, first_gacha = await _project_with_gacha(client, headers, "イベント1", "ガチャ1")
    second_id, second_gacha = await _project_with_gacha(client, headers, "イベント2", "ガチャ2")
    linked_first = await _target(client, headers, first_id, "みるく")
    linked_second = await _target(client, headers, second_id, "みるく", listener_id=linked_first["listener_id"])
    other = await _target(client, headers, second_id, "そら")
    first = await _draw(client, headers, first_id, first_gacha, linked_first["id"], 1)
    second = await _draw(client, headers, second_id, second_gacha, linked_second["id"], 1)
    excluded = await _draw(client, headers, second_id, second_gacha, other["id"], 1)

    response = await _draws(client, headers, listener_id=linked_first["listener_id"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 2
    assert {row["project_id"] for row in body["items"]} == {first_id, second_id}
    assert f"d{first['draw_id']}" in {row["key"] for row in body["items"]}
    assert f"d{second['draw_id']}" in {row["key"] for row in body["items"]}
    assert f"d{excluded['draw_id']}" not in {row["key"] for row in body["items"]}


async def test_state_filter_selects_live_or_voided_draws(client, test_user_token):
    headers = {"Authorization": f"Bearer {test_user_token}"}
    project_id, gacha_id = await _project_with_gacha(client, headers, "状態のイベント", "状態ガチャ")
    target = await _target(client, headers, project_id, "状態の人")
    live = await _draw(client, headers, project_id, gacha_id, target["id"], 1)
    voided = await _draw(client, headers, project_id, gacha_id, target["id"], 1)
    response = await client.post(f"/api/projects/{project_id}/draws/d{voided['draw_id']}/void", headers=headers)
    assert response.status_code == 200, response.text

    all_draws = await _draws(client, headers, state="all")
    live_draws = await _draws(client, headers, state="live")
    voided_draws = await _draws(client, headers, state="voided")
    assert all_draws.status_code == live_draws.status_code == voided_draws.status_code == 200
    assert all_draws.json()["total"] == 2
    assert [row["key"] for row in live_draws.json()["items"]] == [f"d{live['draw_id']}"]
    assert [row["key"] for row in voided_draws.json()["items"]] == [f"d{voided['draw_id']}"]


async def test_other_users_project_id_returns_404(client, test_user_token, test_other_project):
    headers = {"Authorization": f"Bearer {test_user_token}"}
    assert (await _draws(client, headers)).status_code == 200
    response = await _draws(client, headers, project_id=test_other_project.id)
    assert response.status_code == 404


async def test_other_users_project_draws_are_not_returned(
    client, test_user_token, test_other_user_token, test_other_project
):
    headers = {"Authorization": f"Bearer {test_user_token}"}
    other_headers = {"Authorization": f"Bearer {test_other_user_token}"}
    response = await client.post(
        f"/api/projects/{test_other_project.id}/gacha-sets",
        json={"name": "他人ガチャ", "draw_mode": "repeatable", "probability_mode": "weight"},
        headers=other_headers,
    )
    assert response.status_code in (200, 201), response.text
    gacha_id = response.json()["id"]
    response = await client.post(
        f"/api/projects/{test_other_project.id}/gacha-sets/{gacha_id}/prizes",
        json={"name": "他人の景品", "weight": 1, "is_lose": True},
        headers=other_headers,
    )
    assert response.status_code in (200, 201), response.text
    assert (await client.post(
        f"/api/projects/{test_other_project.id}/gacha-sets/{gacha_id}/activate", headers=other_headers
    )).status_code == 200
    response = await client.post(
        f"/api/projects/{test_other_project.id}/targets", json={"name": "他人の参加者"}, headers=other_headers
    )
    target_id = response.json()["id"]
    other = await _draw(client, other_headers, test_other_project.id, gacha_id, target_id, 1)

    response = await _draws(client, headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 0
    assert body["items"] == []
    assert f"d{other['draw_id']}" not in {row["key"] for row in body["items"]}


async def test_date_range_filters_across_projects(client, db_session, test_user_token):
    headers = {"Authorization": f"Bearer {test_user_token}"}
    first_id, first_gacha = await _project_with_gacha(client, headers, "日付1", "ガチャ1")
    second_id, second_gacha = await _project_with_gacha(client, headers, "日付2", "ガチャ2")
    first_target = await _target(client, headers, first_id, "日付一人")
    second_target = await _target(client, headers, second_id, "日付二人")
    early = await _draw(client, headers, first_id, first_gacha, first_target["id"], 1)
    middle = await _draw(client, headers, second_id, second_gacha, second_target["id"], 1)
    late = await _draw(client, headers, first_id, first_gacha, first_target["id"], 1)
    await _set_draw_times(db_session, {
        early["draw_id"]: datetime(2026, 1, 1, 12, tzinfo=timezone.utc),
        middle["draw_id"]: datetime(2026, 1, 2, 12, tzinfo=timezone.utc),
        late["draw_id"]: datetime(2026, 1, 3, 12, tzinfo=timezone.utc),
    })

    response = await _draws(
        client, headers, date_from="2026-01-02T00:00:00Z", date_to="2026-01-03T00:00:00Z"
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 1
    assert [row["key"] for row in body["items"]] == [f"d{middle['draw_id']}"]


async def test_pagination_keeps_total_and_pages(client, test_user_token):
    headers = {"Authorization": f"Bearer {test_user_token}"}
    project_id, gacha_id = await _project_with_gacha(client, headers, "ページのイベント", "ページガチャ")
    target = await _target(client, headers, project_id, "ページの人")
    drawn = [await _draw(client, headers, project_id, gacha_id, target["id"], 1) for _ in range(3)]

    first = await _draws(client, headers, page=1, page_size=2)
    second = await _draws(client, headers, page=2, page_size=2)
    assert first.status_code == second.status_code == 200
    first_body, second_body = first.json(), second.json()
    assert (first_body["total"], first_body["page"], first_body["page_size"], first_body["pages"]) == (3, 1, 2, 2)
    assert len(first_body["items"]) == 2 and len(second_body["items"]) == 1
    assert {row["key"] for row in first_body["items"]}.isdisjoint({row["key"] for row in second_body["items"]})
    assert {row["key"] for row in first_body["items"] + second_body["items"]} == {
        f"d{item['draw_id']}" for item in drawn
    }


async def test_summary_uses_filtered_draws_rolls_and_spent_points(client, test_user_token):
    headers = {"Authorization": f"Bearer {test_user_token}"}
    first_id, first_gacha = await _project_with_gacha(client, headers, "集計1", "集計ガチャ1")
    second_id, second_gacha = await _project_with_gacha(client, headers, "集計2", "集計ガチャ2")
    first_target = await _target(client, headers, first_id, "集計一人")
    second_target = await _target(client, headers, second_id, "集計二人")
    first = await _draw(client, headers, first_id, first_gacha, first_target["id"], 3)
    second = await _draw(client, headers, second_id, second_gacha, second_target["id"], 2)

    response = await _draws(client, headers, project_id=second_id)
    assert response.status_code == 200, response.text
    assert response.json()["summary"] == {"draw_count": 1, "roll_count": 2, "pt_total": 200}

    all_response = await _draws(client, headers)
    assert all_response.status_code == 200, all_response.text
    assert all_response.json()["summary"] == {"draw_count": 2, "roll_count": 5, "pt_total": 500}
    assert {f"d{first['draw_id']}", f"d{second['draw_id']}"}.issubset(
        {row["key"] for row in all_response.json()["items"]}
    )


async def test_existing_project_history_draws_response_stays_unaffected(client, test_user_token):
    headers = {"Authorization": f"Bearer {test_user_token}"}
    project_id, gacha_id = await _project_with_gacha(client, headers, "既存のイベント", "既存ガチャ")
    target = await _target(client, headers, project_id, "既存の人")
    await _draw(client, headers, project_id, gacha_id, target["id"], 1)

    response = await _draws(client, headers)
    assert response.status_code == 200, response.text
    legacy_response = await client.get(
        f"/api/projects/{project_id}/gacha-history/draws", headers=headers
    )
    assert legacy_response.status_code == 200, legacy_response.text
    legacy = legacy_response.json()["items"][0]
    assert set(legacy) == LEGACY_ROW_KEYS
    assert "project_id" not in legacy and "project_name" not in legacy
