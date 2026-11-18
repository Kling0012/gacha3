import re
from pathlib import Path

from app.models.gacha import GachaSet


POINT_SETTINGS = {
    "pt_per_roll": 100,
    "bundle_count": 3,
    "completion_pt": 500,
    "free_roll_count": 2,
}


def _headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _set_url(project_id: int, gacha_set_id: int | None = None) -> str:
    if gacha_set_id is None:
        return f"/api/projects/{project_id}/gacha-sets"
    return f"/api/projects/{project_id}/gacha-sets/{gacha_set_id}"


def _field(gacha_set: GachaSet, name: str):
    assert hasattr(gacha_set, name), f"GachaSet does not define {name}"
    return getattr(gacha_set, name)


async def test_create_gacha_set_with_point_settings_persists_and_returns_them(
    client,
    db_session,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={"name": "Point Gacha", **POINT_SETTINGS},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 201
    body = response.json()
    assert body.get("pt_per_roll") == 100
    assert body.get("bundle_count") == 3
    assert body.get("completion_pt") == 500
    assert body.get("free_roll_count") == 2

    gacha_set = await db_session.get(GachaSet, body["id"])
    assert gacha_set is not None
    assert _field(gacha_set, "pt_per_roll") == 100
    assert _field(gacha_set, "bundle_count") == 3
    assert _field(gacha_set, "completion_pt") == 500
    assert _field(gacha_set, "free_roll_count") == 2


async def test_create_gacha_set_without_point_settings_uses_backward_compatible_defaults(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={"name": "Legacy Gacha"},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 201
    body = response.json()
    assert body.get("pt_per_roll") is None
    assert body.get("bundle_count") is None
    assert body.get("completion_pt") is None
    assert body.get("free_roll_count") == 0
    assert body["draw_mode"] == "repeatable"
    assert body["status"] == "draft"


async def test_read_gacha_set_returns_stored_point_settings(
    client,
    test_user_token,
    test_project,
):
    created = await client.post(
        _set_url(test_project.id),
        json={"name": "Readable Point Gacha", **POINT_SETTINGS},
        headers=_headers(test_user_token),
    )
    assert created.status_code == 201

    response = await client.get(
        _set_url(test_project.id, created.json()["id"]),
        headers=_headers(test_user_token),
    )

    assert response.status_code == 200
    assert response.json().get("pt_per_roll") == 100
    assert response.json().get("bundle_count") == 3
    assert response.json().get("completion_pt") == 500
    assert response.json().get("free_roll_count") == 2


async def test_update_gacha_set_replaces_point_settings(
    client,
    db_session,
    test_user_token,
    test_project,
):
    created = await client.post(
        _set_url(test_project.id),
        json={"name": "Updated Point Gacha", **POINT_SETTINGS},
        headers=_headers(test_user_token),
    )
    assert created.status_code == 201
    gacha_set_id = created.json()["id"]

    response = await client.patch(
        _set_url(test_project.id, gacha_set_id),
        json={
            "pt_per_roll": 120,
            "bundle_count": 5,
            "completion_pt": 600,
            "free_roll_count": 4,
        },
        headers=_headers(test_user_token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body.get("pt_per_roll") == 120
    assert body.get("bundle_count") == 5
    assert body.get("completion_pt") == 600
    assert body.get("free_roll_count") == 4

    gacha_set = await db_session.get(GachaSet, gacha_set_id)
    assert _field(gacha_set, "pt_per_roll") == 120
    assert _field(gacha_set, "bundle_count") == 5
    assert _field(gacha_set, "completion_pt") == 600
    assert _field(gacha_set, "free_roll_count") == 4


async def test_create_gacha_set_rejects_zero_points_per_roll(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={"name": "Invalid Points", "pt_per_roll": 0},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422


async def test_create_gacha_set_rejects_zero_bundle_count(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={"name": "Invalid Bundle", "bundle_count": 0},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422


async def test_create_gacha_set_rejects_bundle_count_over_five(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={"name": "Too Many Bundles", "bundle_count": 6},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422


async def test_create_gacha_set_rejects_zero_completion_points(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={"name": "Invalid Completion", "completion_pt": 0},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422


async def test_create_gacha_set_rejects_zero_free_rolls(
    client,
    test_user_token,
    test_project,
):
    response = await client.post(
        _set_url(test_project.id),
        json={"name": "Invalid Free Rolls", "free_roll_count": 0},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422


async def test_update_gacha_set_rejects_zero_free_rolls(
    client,
    test_user_token,
    test_project,
    test_gacha_set,
):
    response = await client.patch(
        _set_url(test_project.id, test_gacha_set.id),
        json={"free_roll_count": 0},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 422


async def test_gacha_set_without_point_settings_keeps_existing_roll_behavior(
    client,
    test_user_token,
    test_project,
    test_gacha_set_with_prizes,
    test_target,
):
    response = await client.post(
        f"/api/projects/{test_project.id}/gacha-sets/{test_gacha_set_with_prizes.id}/roll",
        json={"target_id": test_target.id, "count": 2},
        headers=_headers(test_user_token),
    )

    assert response.status_code == 200
    body = response.json()
    assert body["total_rolls"] == 2
    assert body["pt_spent"] == 0


def test_migration_adds_gacha_set_point_setting_columns():
    migration_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in Path("backend/alembic/versions").glob("*.py")
    )

    for field_name in POINT_SETTINGS:
        quote_class = "['\"]"
        pattern = rf"sa\.Column\(\s*{quote_class}{field_name}{quote_class}"
        assert re.search(pattern, migration_text), (
            f"No migration defines the {field_name} column"
        )
